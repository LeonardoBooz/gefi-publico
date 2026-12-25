"""Convite para a plataforma: o link de cada pessoa e o reconhecimento de quem traz gente.

Cada pessoa tem um link próprio (`/convite/<apelido>`). Quem abre o link
conta como visita (uma por endereço de rede, sem guardar o endereço); quem
se cadastra por ele e confirma o e-mail conta como trazido. Os trazidos
sobem o nível (Semente, Broto, Árvore, Floresta) e, para quem quiser
aparecer, a posição no ranking.

Não confundir com o convite para um caixa (src/service/convites.py): aquele
chama alguém para dividir as contas; este, para conhecer o Gefi.
"""

import hashlib
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from src.contas.usuario import UsuarioPublico
from src.indicacoes.esquemas import (
    IndicacoesRead,
    ItemDoRanking,
    NivelRead,
    RankingRead,
    TrazidoRead,
)
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import VisitaConvite as VisitaORM
from src.service.notificacoes import notificar

TAMANHO_DO_RANKING = 20


@dataclass(frozen=True)
class Nivel:
    minimo: int
    nome: str
    icone: str


# Crescer junto: cada nível é uma etapa de uma planta.
NIVEIS = (
    Nivel(1, "Semente", "🌱"),
    Nivel(3, "Broto", "🌿"),
    Nivel(10, "Árvore", "🌳"),
    Nivel(25, "Floresta", "🌲"),
)


def nivel_de(trazidos: int) -> Nivel | None:
    alcancados = [n for n in NIVEIS if trazidos >= n.minimo]
    return alcancados[-1] if alcancados else None


def _nivel_read(nivel: Nivel | None) -> NivelRead | None:
    return NivelRead(nome=nivel.nome, icone=nivel.icone, minimo=nivel.minimo) if nivel else None


def quem_convida(session: Session, apelido: str | None) -> UsuarioORM | None:
    """O dono do link, se o apelido existe e a pessoa pode convidar."""
    if not apelido:
        return None
    dono = session.scalars(
        select(UsuarioORM).where(UsuarioORM.apelido == apelido.strip().lstrip("@").lower())
    ).first()
    if dono is None or dono.conta_excluida or dono.em_exemplo or not dono.email_verificado:
        return None
    return dono


def _trazidos(session: Session, dono_id: UUID):
    return (
        select(UsuarioORM)
        .where(
            UsuarioORM.convidado_por == dono_id,
            UsuarioORM.email_verificado.is_(True),
            UsuarioORM.conta_excluida.is_(False),
        )
    )


def contar_trazidos(session: Session, dono_id: UUID) -> int:
    return session.scalar(select(func.count()).select_from(_trazidos(session, dono_id).subquery())) or 0


def ao_confirmar_email(session: Session, usuario: UsuarioORM) -> None:
    """Chamado quando alguém confirma o e-mail: aí ele passa a contar para quem convidou."""
    if usuario.convidado_por is None:
        return
    total = contar_trazidos(session, usuario.convidado_por)
    nivel = nivel_de(total)
    subiu = nivel is not None and nivel.minimo == total
    titulo = f"{usuario.nome} entrou no Gefi pelo seu convite"
    texto = (
        f"Você chegou ao nível {nivel.icone} {nivel.nome}! {total} "
        f"{'pessoa trazida' if total == 1 else 'pessoas trazidas'} até agora."
        if subiu and nivel
        else f"{total} {'pessoa trazida' if total == 1 else 'pessoas trazidas'} até agora. Obrigado!"
    )
    notificar(session, {usuario.convidado_por}, "convite_plataforma", titulo, texto, "/convidar")


class ServiceIndicacoes:
    def __init__(self, session: Session) -> None:
        self.session = session

    def registrar_visita(self, apelido: str, ip: str) -> None:
        """Uma visita por endereço de rede e por dono. Silencioso: não revela se o apelido existe."""
        dono = quem_convida(self.session, apelido)
        if dono is None:
            return
        chave = hashlib.sha256(f"{dono.id}:{ip}".encode()).hexdigest()
        self.session.execute(
            insert(VisitaORM).values(dono_id=dono.id, chave=chave).on_conflict_do_nothing()
        )
        self.session.commit()

    def apresentacao(self, apelido: str) -> UsuarioPublico | None:
        """Quem convidou, para a página do link dizer "a Ana te chamou"."""
        dono = quem_convida(self.session, apelido)
        return UsuarioPublico.model_validate(dono) if dono else None

    def minhas(self, usuario: UsuarioORM) -> IndicacoesRead:
        trazidos = list(self.session.scalars(_trazidos(self.session, usuario.id).order_by(UsuarioORM.data_inscricao.desc())))
        pendentes = self.session.scalar(
            select(func.count()).where(
                UsuarioORM.convidado_por == usuario.id,
                UsuarioORM.email_verificado.is_(False),
                UsuarioORM.conta_excluida.is_(False),
            )
        ) or 0
        visitas = self.session.scalar(
            select(func.count()).where(VisitaORM.dono_id == usuario.id)
        ) or 0
        total = len(trazidos)
        nivel = nivel_de(total)
        proximo = next((n for n in NIVEIS if n.minimo > total), None)
        return IndicacoesRead(
            apelido=usuario.apelido,
            visitas=visitas,
            trazidos=total,
            aguardando_confirmacao=pendentes,
            nivel=_nivel_read(nivel),
            proximo_nivel=_nivel_read(proximo),
            faltam=(proximo.minimo - total) if proximo else 0,
            no_ranking=usuario.ranking_convites,
            posicao=self._posicao(usuario.id, total),
            pessoas=[
                TrazidoRead(usuario=UsuarioPublico.model_validate(u), desde=u.data_inscricao)
                for u in trazidos
            ],
            niveis=[_nivel_read(n) for n in NIVEIS],
        )

    def _contagens(self):
        convidado = UsuarioORM.__table__.alias("convidado")
        return (
            select(convidado.c.convidado_por.label("dono"), func.count().label("total"))
            .where(
                convidado.c.convidado_por.is_not(None),
                convidado.c.email_verificado.is_(True),
                convidado.c.conta_excluida.is_(False),
            )
            .group_by(convidado.c.convidado_por)
            .subquery()
        )

    def _posicao(self, usuario_id: UUID, total: int) -> int | None:
        """Entre quem aparece no ranking, quantos trouxeram mais (+1). Nulo sem trazidos."""
        if total == 0:
            return None
        contagens = self._contagens()
        acima = self.session.scalar(
            select(func.count())
            .select_from(contagens)
            .join(UsuarioORM, UsuarioORM.id == contagens.c.dono)
            .where(
                contagens.c.total > total,
                UsuarioORM.ranking_convites.is_(True),
                UsuarioORM.conta_excluida.is_(False),
                UsuarioORM.id != usuario_id,
            )
        ) or 0
        return acima + 1

    def ranking(self, usuario: UsuarioORM) -> RankingRead:
        contagens = self._contagens()
        linhas = self.session.execute(
            select(UsuarioORM, contagens.c.total)
            .join(contagens, contagens.c.dono == UsuarioORM.id)
            .where(UsuarioORM.ranking_convites.is_(True), UsuarioORM.conta_excluida.is_(False))
            .order_by(contagens.c.total.desc(), UsuarioORM.data_inscricao)
            .limit(TAMANHO_DO_RANKING)
        ).all()
        return RankingRead(
            itens=[
                ItemDoRanking(
                    posicao=i,
                    usuario=UsuarioPublico.model_validate(u),
                    trazidos=total,
                    nivel=_nivel_read(nivel_de(total)),
                    sou_eu=u.id == usuario.id,
                )
                for i, (u, total) in enumerate(linhas, start=1)
            ],
            no_ranking=usuario.ranking_convites,
        )

    def aparecer_no_ranking(self, usuario: UsuarioORM, aparecer: bool) -> RankingRead:
        usuario.ranking_convites = aparecer
        self.session.commit()
        return self.ranking(usuario)
