"""Apoio financeiro ao Gefi e o reconhecimento de quem apoia.

Fluxo: a pessoa escolhe o valor, o Gefi pede o Pix ao Mercado Pago (e o
link do Checkout Pro, de reserva), e a tela consulta até o pagamento
cair. O webhook, quando chega, só antecipa essa consulta.

Nada é aprovado pelo que o cliente ou o aviso dizem: a situação vem
sempre de uma leitura na API do Mercado Pago, pela referência do apoio.
"""

import logging
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src import config
from src.apoio import mercadopago as mp
from src.apoio import niveis
from src.apoio.esquemas import (
    ApoiadorMural,
    ApoioConfig,
    ApoioRead,
    ConquistaRead,
    MeuApoio,
    NivelRead,
)
from src.orm.models import (
    APOIO_APROVADO,
    APOIO_EXPIRADO,
    APOIO_PENDENTE,
    APOIO_RECUSADO,
    agora,
)
from src.orm.models import Apoio as ApoioORM
from src.orm.models import Usuario as UsuarioORM
from src.service.erros import ConflitoError, NaoEncontradoError

logger = logging.getLogger("gefi.apoios")

SUGERIDOS = [5, 10, 25, 50, 100]
DESCRICAO = "Apoio ao Gefi"
# Entre duas consultas ao Mercado Pago pelo mesmo apoio. A tela pergunta a
# cada poucos segundos; isto impede que várias abas multipliquem as chamadas.
INTERVALO_CONSULTA = timedelta(seconds=4)


def _nivel(n: niveis.Nivel | None) -> NivelRead | None:
    return NivelRead(**n.__dict__) if n else None


def _ler(a: ApoioORM) -> ApoioRead:
    return ApoioRead(
        id=a.id,
        valor=a.valor,
        situacao=a.situacao,
        # Depois de pago ou vencido, o QR não serve para nada: não volta.
        pix_copia_e_cola=a.pix_copia_e_cola if a.situacao == APOIO_PENDENTE else None,
        pix_qr_base64=a.pix_qr_base64 if a.situacao == APOIO_PENDENTE else None,
        checkout_url=a.checkout_url if a.situacao == APOIO_PENDENTE else None,
        criado_em=a.criado_em,
        expira_em=a.expira_em,
        aprovado_em=a.aprovado_em,
    )


def _aviso_url() -> str | None:
    # O Mercado Pago só avisa endereço público em https; em desenvolvimento
    # a tela consulta sozinha.
    if config.APP_BASE_URL.startswith("https://"):
        return f"{config.APP_BASE_URL}/api/apoios/aviso"
    return None


class ServiceApoios:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ----------------------------------------------------------- leitura --

    @staticmethod
    def configuracao() -> ApoioConfig:
        return ApoioConfig(
            habilitado=mp.disponivel(),
            minimo=config.APOIO_MINIMO,
            maximo=config.APOIO_MAXIMO,
            sugeridos=[v for v in SUGERIDOS if config.APOIO_MINIMO <= v <= config.APOIO_MAXIMO],
            niveis=[_nivel(n) for n in niveis.NIVEIS],
        )

    def _aprovados(self, usuario_id: UUID) -> list[ApoioORM]:
        return list(
            self.session.scalars(
                select(ApoioORM)
                .where(ApoioORM.usuario_id == usuario_id, ApoioORM.situacao == APOIO_APROVADO)
                .order_by(ApoioORM.aprovado_em)
            )
        )

    def _posicao(self, usuario_id: UUID) -> int | None:
        """Ordem de chegada entre quem já apoiou (1 = primeira pessoa)."""
        primeiros = (
            select(ApoioORM.usuario_id, func.min(ApoioORM.aprovado_em).label("primeiro"))
            .where(ApoioORM.situacao == APOIO_APROVADO, ApoioORM.usuario_id.is_not(None))
            .group_by(ApoioORM.usuario_id)
            .subquery()
        )
        meu = self.session.scalar(select(primeiros.c.primeiro).where(primeiros.c.usuario_id == usuario_id))
        if meu is None:
            return None
        return self.session.scalar(select(func.count()).select_from(primeiros).where(primeiros.c.primeiro <= meu))

    def meu(self, usuario: UsuarioORM) -> MeuApoio:
        aprovados = self._aprovados(usuario.id)
        total = sum((a.valor for a in aprovados), Decimal(0))
        seguinte = niveis.proximo(total)
        historico = self.session.scalars(
            select(ApoioORM)
            .where(ApoioORM.usuario_id == usuario.id, ApoioORM.situacao != APOIO_PENDENTE)
            .order_by(ApoioORM.criado_em.desc())
            .limit(20)
        )
        return MeuApoio(
            total=total,
            nivel=_nivel(niveis.nivel_de(total)),
            proximo=_nivel(seguinte),
            falta_para_proximo=(seguinte.a_partir_de - total) if seguinte else None,
            conquistas=[
                ConquistaRead(**c.__dict__)
                for c in niveis.conquistas(
                    [(a.valor, a.aprovado_em) for a in aprovados], self._posicao(usuario.id)
                )
            ],
            visivel=usuario.apoio_visivel,
            historico=[_ler(a) for a in historico],
        )

    def mural(self) -> list[ApoiadorMural]:
        """Quem apoia e quis aparecer. Só nome e nível: valor nunca."""
        desde = (
            select(ApoioORM.usuario_id, func.min(ApoioORM.aprovado_em).label("desde"))
            .where(ApoioORM.situacao == APOIO_APROVADO)
            .group_by(ApoioORM.usuario_id)
            .subquery()
        )
        linhas = self.session.execute(
            select(UsuarioORM, desde.c.desde)
            .join(desde, desde.c.usuario_id == UsuarioORM.id)
            .where(UsuarioORM.apoio_selo.is_not(None), UsuarioORM.conta_excluida.is_(False))
        ).all()
        ordem = {n.id: i for i, n in enumerate(niveis.NIVEIS)}
        nomes = {n.id: n.nome for n in niveis.NIVEIS}
        linhas.sort(key=lambda l: (-ordem.get(l[0].apoio_selo, -1), l[1]))
        return [
            ApoiadorMural(
                # Nome e a inicial do sobrenome: reconhece sem expor.
                nome=f"{u.nome} {u.ultimo_nome[0]}." if u.ultimo_nome else u.nome,
                nivel=u.apoio_selo,
                nivel_nome=nomes[u.apoio_selo],
                desde=quando.date(),
            )
            for u, quando in linhas[:200]
        ]

    # ------------------------------------------------------------ escrita --

    def criar(self, usuario: UsuarioORM, valor: Decimal) -> ApoioRead:
        if not mp.disponivel():
            raise ConflitoError("O apoio financeiro ainda não está disponível.")
        momento = agora()
        apoio = ApoioORM(
            usuario_id=usuario.id,
            valor=valor,
            criado_em=momento,
            expira_em=momento + timedelta(minutes=config.APOIO_EXPIRA_MINUTOS),
        )
        self.session.add(apoio)
        self.session.flush()

        referencia = str(apoio.id)
        try:
            pix = mp.criar_pix(referencia, valor, usuario.email, DESCRICAO, apoio.expira_em, _aviso_url())
            apoio.pix_copia_e_cola = pix["copia_e_cola"]
            apoio.pix_qr_base64 = pix["qr_base64"]
            apoio.mp_pagamento_id = pix["id"]
        except mp.PagamentoIndisponivel:
            logger.info("Pix direto indisponível; segue com o Checkout Pro")
        try:
            preferencia = mp.criar_preferencia(
                referencia, valor, DESCRICAO, apoio.expira_em,
                f"{config.APP_BASE_URL}/apoiar?apoio={referencia}", _aviso_url(),
            )
            apoio.checkout_url = preferencia["url"]
        except mp.PagamentoIndisponivel:
            logger.info("Checkout Pro indisponível")

        if not (apoio.pix_copia_e_cola or apoio.checkout_url):
            self.session.rollback()
            raise ConflitoError("O Mercado Pago não respondeu agora. Tente de novo em instantes.")
        self.session.commit()
        return _ler(apoio)

    def consultar(self, apoio_id: UUID, usuario: UsuarioORM) -> ApoioRead:
        apoio = self.session.get(ApoioORM, apoio_id)
        if apoio is None or apoio.usuario_id != usuario.id:
            raise NaoEncontradoError("Apoio não encontrado")
        if apoio.situacao == APOIO_PENDENTE and (
            apoio.verificado_em is None or agora() - apoio.verificado_em >= INTERVALO_CONSULTA
        ):
            self.atualizar(apoio)
        return _ler(apoio)

    def atualizar(self, apoio: ApoioORM) -> None:
        """Relê no Mercado Pago e aplica. Falha de rede deixa como está."""
        try:
            pagamentos = mp.pagamentos_da_referencia(str(apoio.id))
            # A busca do Mercado Pago demora a indexar o pagamento recém-
            # criado. O do Pix direto já tem id conhecido: lê direto.
            if apoio.mp_pagamento_id and not any(
                str(p.get("id")) == apoio.mp_pagamento_id for p in pagamentos
            ):
                pagamentos.append(mp.pagamento(apoio.mp_pagamento_id))
        except mp.PagamentoIndisponivel:
            return
        apoio.verificado_em = agora()
        aprovado = next((p for p in pagamentos if p.get("status") == "approved"), None)
        if aprovado is not None:
            self._aprovar(apoio, aprovado)
        elif apoio.situacao == APOIO_PENDENTE and agora() > apoio.expira_em:
            vivos = [p for p in pagamentos if p.get("status") in ("pending", "in_process", "authorized")]
            if not vivos:
                recusados = any(p.get("status") in ("rejected", "cancelled") for p in pagamentos)
                apoio.situacao = APOIO_RECUSADO if recusados and not apoio.pix_copia_e_cola else APOIO_EXPIRADO
        self.session.commit()

    def _aprovar(self, apoio: ApoioORM, pagamento: dict) -> None:
        if apoio.situacao == APOIO_APROVADO:
            return
        apoio.situacao = APOIO_APROVADO
        apoio.aprovado_em = agora()
        apoio.mp_pagamento_id = str(pagamento.get("id"))
        # Vale o que foi pago, não o que foi pedido.
        pago = pagamento.get("transaction_amount")
        if pago is not None:
            apoio.valor = Decimal(str(pago)).quantize(Decimal("0.01"))
        self.session.flush()
        if apoio.usuario_id:
            self._atualizar_selo(self.session.get(UsuarioORM, apoio.usuario_id))

    def _atualizar_selo(self, usuario: UsuarioORM) -> None:
        total = sum((a.valor for a in self._aprovados(usuario.id)), Decimal(0))
        nivel = niveis.nivel_de(total)
        usuario.apoio_selo = nivel.id if (nivel and usuario.apoio_visivel) else None

    def definir_visibilidade(self, usuario: UsuarioORM, visivel: bool) -> MeuApoio:
        usuario.apoio_visivel = visivel
        self._atualizar_selo(usuario)
        self.session.commit()
        return self.meu(usuario)

    def aviso(self, pagamento_id: str) -> None:
        """Webhook: descobre o apoio pelo pagamento e relê tudo."""
        try:
            pagamento = mp.pagamento(pagamento_id)
        except mp.PagamentoIndisponivel:
            return
        referencia = pagamento.get("external_reference") or ""
        try:
            apoio = self.session.get(ApoioORM, UUID(referencia))
        except ValueError:
            return
        # Não só pendente: um cartão aprovado depois do prazo ainda conta.
        if apoio is not None and apoio.situacao != APOIO_APROVADO:
            self.atualizar(apoio)
