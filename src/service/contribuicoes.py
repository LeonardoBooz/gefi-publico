"""Contribuição mensal de um caixa: quem deve, quem pagou, quem conferiu.

O desenho está em docs/redesenho-caixas.md. Em resumo:

- o administrador liga a contribuição (valor, dia de vencimento, mês de
  início) e cada pessoa deve a partir de `MEMBROS.contribui_desde`;
- as linhas do mês (CONTRIBUICAO) nascem quando alguém abre o caixa, em
  `sincronizar`, sem tarefa agendada;
- o membro DECLARA o que pagou, a tesouraria CONFIRMA (o que gera a
  entrada no caixa) ou CONTESTA com um motivo;
- a tesouraria também REGISTRA direto o que recebeu em mão, já confirmado;
- a situação do mês é calculada, nunca guardada;
- o dinheiro não vem do nada: todo pagamento confirmado tem a SAÍDA
  correspondente na conta pessoal de quem pagou, apontada pela pessoa ou
  criada pelo Gefi (ver src/service/origem.py).
"""

import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from src.contas.contribuicoes import (
    ContribuicaoRead,
    OrigemPossivel,
    PagamentoConfirmar,
    PagamentoContestar,
    PagamentoCreate,
    PagamentoRead,
)
from src.contas.usuario import UsuarioPublico
from src.orm.models import (
    ORIGEM_CONTRIBUICAO,
    ORIGEM_REPASSE,
    PAGAMENTO_CONFIRMADO,
    PAGAMENTO_CONTESTADO,
    PAGAMENTO_DECLARADO,
    PAPEIS_DA_TESOURARIA,
    TIPO_CONTA_PESSOAL,
    agora,
)
from src.orm.models import Anexo as AnexoORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Contribuicao as ContribuicaoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import PagamentoContribuicao as PagamentoORM
from src.orm.models import Usuario as UsuarioORM
from src.service import conta_pessoal, notificacoes, origem
from src.service.erros import ConflitoError, NaoEncontradoError, ProibidoError

logger = logging.getLogger("gefi.contribuicoes")

# Horário de Brasília, sem horário de verão desde 2019. Fixo em vez de
# zoneinfo: no Windows o zoneinfo exige o pacote tzdata, e o "hoje" que
# decide se uma contribuição está atrasada não pode depender disso.
FUSO = timezone(timedelta(hours=-3))
ZERO = Decimal("0.00")


def hoje() -> date:
    return datetime.now(FUSO).date()


def mes(dia: date) -> date:
    """O dia 1 do mês: é assim que uma competência é guardada."""
    return dia.replace(day=1)


def mes_seguinte(dia: date) -> date:
    return date(dia.year + dia.month // 12, dia.month % 12 + 1, 1)


def _meses(de: date, ate: date):
    atual = mes(de)
    while atual <= ate:
        yield atual
        atual = mes_seguinte(atual)


def validar_configuracao(session: Session, conta: ContaORM, inicio_antes: date | None) -> None:
    """Confere a configuração depois de aplicada, antes do commit.

    Chamada por `ServiceContas.atualizar`. Ligada, a contribuição precisa
    dos três campos. Se o início andar para a frente, os meses que ficaram
    antes dele e ainda não têm pagamento nenhum deixam de ser cobrados.
    """
    if conta.tipo == TIPO_CONTA_PESSOAL and conta.reserva_votacao_acima is not None:
        raise ConflitoError("Na conta pessoal não há votação: só você reserva.")
    if conta.contribuicao_valor is None:
        return
    if conta.tipo == TIPO_CONTA_PESSOAL:
        raise ConflitoError("A conta pessoal não tem contribuição: não há com quem dividir.")
    if conta.contribuicao_dia is None or conta.contribuicao_inicio is None:
        raise ConflitoError(
            "Para ligar a contribuição, informe também o dia de vencimento e o mês de início."
        )
    conta.contribuicao_inicio = mes(conta.contribuicao_inicio)
    if inicio_antes is not None and conta.contribuicao_inicio > inicio_antes:
        podar(session, conta.id, conta.contribuicao_inicio)


def podar(session: Session, conta_id: UUID, antes_de: date, usuario_id: UUID | None = None) -> None:
    """Apaga as cobranças anteriores a `antes_de` que não têm pagamento.

    Mês com qualquer pagamento (mesmo contestado) fica: é histórico.
    """
    sem_pagamento = ~exists().where(PagamentoORM.contribuicao_id == ContribuicaoORM.id)
    filtro = [
        ContribuicaoORM.conta_id == conta_id,
        ContribuicaoORM.competencia < mes(antes_de),
        sem_pagamento,
    ]
    if usuario_id is not None:
        filtro.append(ContribuicaoORM.usuario_id == usuario_id)
    session.execute(delete(ContribuicaoORM).where(*filtro).execution_options(synchronize_session=False))


def remover_do_caixa(session: Session, conta_id: UUID) -> None:
    """Para a remoção do caixa. Pagamento confirmado tem lançamento, e caixa
    com lançamento já não pode ser removido; o que sobra aqui é pendente."""
    remover_do_caixa_em_lote(session, [conta_id])


def remover_do_caixa_em_lote(session: Session, contas: list[UUID]) -> None:
    ids = select(ContribuicaoORM.id).where(ContribuicaoORM.conta_id.in_(contas))
    pagamentos = select(PagamentoORM.id).where(PagamentoORM.contribuicao_id.in_(ids))
    # Comprovante aponta o pagamento: sai antes (o arquivo em disco já foi
    # levado por anexos.apagar_do_caixa, quando há).
    session.execute(delete(AnexoORM).where(AnexoORM.pagamento_id.in_(pagamentos)))
    session.execute(delete(PagamentoORM).where(PagamentoORM.contribuicao_id.in_(ids)))
    session.execute(delete(ContribuicaoORM).where(ContribuicaoORM.conta_id.in_(contas)))


class ServiceContribuicoes:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- as linhas do mês ---------------------------------------------

    def sincronizar(self, conta_id: UUID) -> None:
        """Cria as cobranças que faltam, até o mês corrente.

        Idempotente e segura em paralelo: dois membros abrindo o caixa ao
        mesmo tempo esbarram na unicidade (caixa, pessoa, mês), e o
        `ON CONFLICT DO NOTHING` deixa só uma linha.
        """
        conta = self.session.get(ContaORM, conta_id)
        if conta is None or conta.contribuicao_valor is None:
            return

        ate = mes(hoje())
        linhas = []
        for vinculo in self.session.scalars(
            select(MembroORM).where(MembroORM.conta == conta_id)
        ):
            inicio = conta.contribuicao_inicio
            if vinculo.contribui_desde is not None:
                inicio = max(inicio, mes(vinculo.contribui_desde))
            for competencia in _meses(inicio, ate):
                linhas.append(
                    {
                        "id": uuid4(),
                        "conta_id": conta_id,
                        "usuario_id": vinculo.membro,
                        "competencia": competencia,
                        "vencimento": competencia.replace(day=conta.contribuicao_dia),
                        "valor_devido": conta.contribuicao_valor,
                        "criada_em": agora(),
                    }
                )
        if linhas:
            self.session.execute(
                insert(ContribuicaoORM)
                .values(linhas)
                .on_conflict_do_nothing(constraint="uq_contribuicao_mes")
            )
        self.session.commit()

    # --- leitura ------------------------------------------------------

    def quadro(self, conta_id: UUID, competencia: date | None) -> list[ContribuicaoRead]:
        """Todos do mês: quem pagou e quem falta. Visível a todo membro —
        o dinheiro é do grupo, como os lançamentos."""
        self.sincronizar(conta_id)
        linhas = self.session.scalars(
            self._consulta()
            .join(ContribuicaoORM.usuario)
            .where(
                ContribuicaoORM.conta_id == conta_id,
                ContribuicaoORM.competencia == mes(competencia or hoje()),
            )
            .order_by(UsuarioORM.nome, UsuarioORM.ultimo_nome)
        ).all()
        return [self._leitura(c) for c in linhas]

    def minhas(self, conta_id: UUID, usuario_id: UUID) -> list[ContribuicaoRead]:
        self.sincronizar(conta_id)
        linhas = self.session.scalars(
            self._consulta()
            .where(
                ContribuicaoORM.conta_id == conta_id,
                ContribuicaoORM.usuario_id == usuario_id,
            )
            .order_by(ContribuicaoORM.competencia.desc())
        ).all()
        return [self._leitura(c) for c in linhas]

    def fila(self, conta_id: UUID) -> list[PagamentoRead]:
        """Declarações esperando a tesouraria, das mais antigas para as novas."""
        pagamentos = self.session.scalars(
            select(PagamentoORM)
            .join(PagamentoORM.contribuicao)
            .where(
                ContribuicaoORM.conta_id == conta_id,
                PagamentoORM.situacao == PAGAMENTO_DECLARADO,
            )
            .order_by(PagamentoORM.declarado_em)
            .options(selectinload(PagamentoORM.contribuicao).selectinload(ContribuicaoORM.usuario))
        ).all()
        return [self._pagamento(p) for p in pagamentos]

    # --- o ciclo do pagamento -----------------------------------------

    def pagar(
        self, conta_id: UUID, contribuicao_id: UUID, dados: PagamentoCreate, membro: MembroORM
    ) -> PagamentoRead:
        """Declara o próprio pagamento, ou registra o de alguém (tesouraria).

        Segunda barreira, depois da porta (VER_CONTA): a regra depende de
        DE QUEM é a contribuição, que a porta não conhece.
        """
        contribuicao = self._contribuicao(conta_id, contribuicao_id)
        propria = contribuicao.usuario_id == membro.membro
        da_tesouraria = membro.papel in PAPEIS_DA_TESOURARIA

        if not propria and not da_tesouraria:
            raise ProibidoError(
                "Só a própria pessoa declara o pagamento dela; a tesouraria registra pelos outros."
            )
        if dados.ja_recebido and not da_tesouraria:
            raise ProibidoError("Só a tesouraria registra um pagamento como já recebido.")
        self._exigir_sem_declaracao_aberta(contribuicao, propria)
        if self._confirmado(contribuicao) >= contribuicao.valor_devido:
            raise ConflitoError("Este mês já está quitado.")
        if dados.origem_id is not None:
            # A conta pessoal é só da pessoa: ninguém aponta lançamento dela
            # por ela.
            if not propria:
                raise ProibidoError("Só quem pagou aponta de onde o dinheiro saiu.")
            pessoal = conta_pessoal.garantir(self.session, membro.membro)
            origem.exigir_livre(self.session, dados.origem_id, pessoal.id, credito=False)

        pagamento = PagamentoORM(
            contribuicao_id=contribuicao.id,
            valor_declarado=dados.valor,
            observacao=dados.observacao.strip(),
            declarado_por=membro.membro,
            origem_id=dados.origem_id,
        )
        self.session.add(pagamento)
        try:
            self.session.flush()
        except IntegrityError:
            # Duas declarações ao mesmo tempo (duplo clique, duas abas): o
            # índice único do banco segura a segunda.
            self.session.rollback()
            raise ConflitoError("Já há uma declaração deste mês esperando a tesouraria.") from None

        # Pela outra pessoa, a tesouraria só registra o que já recebeu: não
        # faz sentido declarar em nome de alguém e depois conferir a si mesma.
        ja_confirmado = da_tesouraria and (not propria or dados.ja_recebido)
        if ja_confirmado:
            self._confirmar(pagamento, contribuicao, dados.valor, membro.membro)

        self.session.commit()
        self.session.refresh(pagamento)
        if ja_confirmado:
            self._avisar_confirmacao(pagamento, membro.membro)
        else:
            self._avisar_tesouraria(contribuicao, pagamento)
        return self._pagamento(pagamento)

    def origens_possiveis(
        self, conta_id: UUID, contribuicao_id: UUID, usuario_id: UUID
    ) -> list[OrigemPossivel]:
        """Saídas recentes de Minhas finanças que podem ter pago esta cobrança.

        As de valor igual ao devido vêm primeiro: costuma ser uma delas.
        """
        contribuicao = self._contribuicao(conta_id, contribuicao_id)
        if contribuicao.usuario_id != usuario_id:
            raise ProibidoError("Só quem deve aponta de onde o dinheiro saiu.")
        pessoal = conta_pessoal.garantir(self.session, usuario_id)
        desde = agora() - origem.JANELA_ORIGEM
        candidatas = origem.livres(self.session, pessoal.id, credito=False, desde=desde, limite=60)
        candidatas.sort(key=lambda par: par[1].valor != contribuicao.valor_devido)
        return [
            OrigemPossivel(id=t.id, data=t.data_efetivacao, descricao=t.descricao, valor=f.valor)
            for t, f in candidatas[:20]
        ]

    def confirmar(
        self, conta_id: UUID, pagamento_id: UUID, dados: PagamentoConfirmar, usuario_id: UUID
    ) -> PagamentoRead:
        pagamento = self._declarado(conta_id, pagamento_id)
        valor = dados.valor_recebido or pagamento.valor_declarado
        self._confirmar(pagamento, pagamento.contribuicao, valor, usuario_id)
        self.session.commit()
        self.session.refresh(pagamento)
        self._avisar_confirmacao(pagamento, usuario_id)
        return self._pagamento(pagamento)

    def contestar(
        self, conta_id: UUID, pagamento_id: UUID, dados: PagamentoContestar, usuario_id: UUID
    ) -> PagamentoRead:
        pagamento = self._declarado(conta_id, pagamento_id)
        pagamento.situacao = PAGAMENTO_CONTESTADO
        pagamento.motivo = dados.motivo.strip()
        # Solta a saída apontada: ela pode ser a origem da declaração corrigida.
        pagamento.origem_id = None
        pagamento.conferido_por = usuario_id
        pagamento.conferido_em = agora()
        self.session.commit()
        self.session.refresh(pagamento)
        self._avisar_contestacao(pagamento)
        return self._pagamento(pagamento)

    # --- internos -----------------------------------------------------

    def _confirmar(
        self, pagamento: PagamentoORM, contribuicao: ContribuicaoORM, valor: Decimal, usuario_id: UUID
    ) -> None:
        """Marca como confirmado e lança a ENTRADA no caixa.

        Sem origem apontada, cria também a SAÍDA na conta pessoal de quem
        pagou, com a data em que a pessoa disse ter pago. Se o extrato dela
        trouxer esse débito depois, a importação adota esta saída.
        """
        pessoa = contribuicao.usuario
        descricao = f"Contribuição {pessoa.nome} {contribuicao.competencia:%m/%Y}"
        transacao = origem.criar(
            self.session,
            conta_id=contribuicao.conta_id,
            usuario_id=usuario_id,
            descricao=descricao,
            valor=valor,
            credito=True,
            data=agora(),
            origem=ORIGEM_CONTRIBUICAO,
        )
        if pagamento.origem_id is None:
            caixa = self.session.get(ContaORM, contribuicao.conta_id)
            pessoal = conta_pessoal.garantir(self.session, pessoa.id)
            saida = origem.criar(
                self.session,
                conta_id=pessoal.id,
                usuario_id=pessoa.id,
                descricao=f"Contribuição {caixa.nome} {contribuicao.competencia:%m/%Y}",
                valor=valor,
                credito=False,
                data=pagamento.declarado_em,
                origem=ORIGEM_REPASSE,
            )
            pagamento.origem_id = saida.id

        pagamento.situacao = PAGAMENTO_CONFIRMADO
        pagamento.valor_recebido = valor
        pagamento.conferido_por = usuario_id
        pagamento.conferido_em = agora()
        pagamento.transacao_id = transacao.id

    @staticmethod
    def _confirmado(contribuicao: ContribuicaoORM) -> Decimal:
        return sum(
            (p.valor_recebido for p in contribuicao.pagamentos
             if p.situacao == PAGAMENTO_CONFIRMADO and p.valor_recebido is not None),
            ZERO,
        )

    @staticmethod
    def _exigir_sem_declaracao_aberta(contribuicao: ContribuicaoORM, propria: bool) -> None:
        """Uma declaração aberta por mês: a segunda viraria entrada em dobro.

        Vale também para a tesouraria registrar o que recebeu em mão: se a
        pessoa já declarou, o caminho é confirmar (ou contestar) a declaração.
        """
        aberta = next((p for p in contribuicao.pagamentos if p.situacao == PAGAMENTO_DECLARADO), None)
        if aberta is None:
            return
        if propria:
            raise ConflitoError("Você já declarou este mês: espere a tesouraria conferir.")
        raise ConflitoError(
            f"{contribuicao.usuario.nome} já declarou {aberta.valor_declarado:.2f} neste mês: "
            "confirme ou conteste a declaração na fila em vez de registrar outra."
        )

    def _consulta(self):
        return select(ContribuicaoORM).options(
            selectinload(ContribuicaoORM.usuario),
            selectinload(ContribuicaoORM.pagamentos).selectinload(PagamentoORM.quem_declarou),
            selectinload(ContribuicaoORM.pagamentos).selectinload(PagamentoORM.quem_conferiu),
        )

    def _contribuicao(self, conta_id: UUID, contribuicao_id: UUID) -> ContribuicaoORM:
        contribuicao = self.session.get(ContribuicaoORM, contribuicao_id)
        if contribuicao is None or contribuicao.conta_id != conta_id:
            raise NaoEncontradoError(f"Contribuição {contribuicao_id} não encontrada")
        return contribuicao

    def _declarado(self, conta_id: UUID, pagamento_id: UUID) -> PagamentoORM:
        pagamento = self.session.get(PagamentoORM, pagamento_id)
        if pagamento is None or pagamento.contribuicao.conta_id != conta_id:
            raise NaoEncontradoError(f"Pagamento {pagamento_id} não encontrado")
        if pagamento.situacao != PAGAMENTO_DECLARADO:
            raise ConflitoError("Este pagamento já foi conferido.")
        return pagamento

    @staticmethod
    def situacao(contribuicao: ContribuicaoORM, confirmado: Decimal, dia: date) -> str:
        if confirmado >= contribuicao.valor_devido:
            return "em_dia"
        if any(p.situacao == PAGAMENTO_DECLARADO for p in contribuicao.pagamentos):
            return "aguardando"
        if dia > contribuicao.vencimento:
            return "atrasado"
        if confirmado > 0:
            return "parcial"
        return "a_vencer"

    def _leitura(self, contribuicao: ContribuicaoORM) -> ContribuicaoRead:
        confirmado = self._confirmado(contribuicao)
        return ContribuicaoRead(
            id=contribuicao.id,
            usuario=UsuarioPublico.model_validate(contribuicao.usuario),
            competencia=contribuicao.competencia,
            vencimento=contribuicao.vencimento,
            valor_devido=contribuicao.valor_devido,
            valor_confirmado=confirmado,
            falta=max(contribuicao.valor_devido - confirmado, ZERO),
            situacao=self.situacao(contribuicao, confirmado, hoje()),
            pagamentos=[self._pagamento(p) for p in contribuicao.pagamentos],
        )

    def _pagamento(self, pagamento: PagamentoORM) -> PagamentoRead:
        contribuicao = pagamento.contribuicao
        comprovantes = self.session.scalar(
            select(func.count()).select_from(AnexoORM).where(AnexoORM.pagamento_id == pagamento.id)
        )
        return PagamentoRead(
            id=pagamento.id,
            contribuicao_id=contribuicao.id,
            competencia=contribuicao.competencia,
            devedor=UsuarioPublico.model_validate(contribuicao.usuario),
            valor_declarado=pagamento.valor_declarado,
            valor_recebido=pagamento.valor_recebido,
            situacao=pagamento.situacao,
            observacao=pagamento.observacao,
            declarado_por=UsuarioPublico.model_validate(pagamento.quem_declarou),
            declarado_em=pagamento.declarado_em,
            conferido_por=(
                UsuarioPublico.model_validate(pagamento.quem_conferiu)
                if pagamento.quem_conferiu is not None
                else None
            ),
            conferido_em=pagamento.conferido_em,
            motivo=pagamento.motivo,
            autoconfirmado=(
                pagamento.situacao == PAGAMENTO_CONFIRMADO
                and pagamento.conferido_por == contribuicao.usuario_id
            ),
            transacao_id=pagamento.transacao_id,
            origem_registrada=pagamento.origem_id is not None,
            comprovantes=comprovantes,
        )

    # --- e-mails ------------------------------------------------------
    #
    # Depois do commit e sem derrubar nada: o aviso é conveniência, a
    # declaração já está gravada e aparece na fila de qualquer jeito.

    def _avisar_tesouraria(self, contribuicao: ContribuicaoORM, pagamento: PagamentoORM) -> None:
        conta = self.session.get(ContaORM, contribuicao.conta_id)
        destinos = self.session.scalars(
            select(MembroORM.membro).where(
                MembroORM.conta == conta.id,
                MembroORM.papel.in_(PAPEIS_DA_TESOURARIA),
                MembroORM.membro != pagamento.declarado_por,
            )
        ).all()
        quem = contribuicao.usuario.nome
        notificacoes.notificar(
            self.session,
            destinos,
            "contribuicao_declarada",
            f"{quem} declarou um pagamento em {conta.nome}",
            f"{quem} declarou ter pago R$ {pagamento.valor_declarado:.2f} da "
            f"contribuição de {contribuicao.competencia:%m/%Y}. Confira no "
            f"extrato do caixa e confirme ou conteste.",
            f"/contas/{conta.id}",
            conta.id,
        )

    def _avisar_contestacao(self, pagamento: PagamentoORM) -> None:
        contribuicao = pagamento.contribuicao
        conta = self.session.get(ContaORM, contribuicao.conta_id)
        notificacoes.notificar(
            self.session,
            [pagamento.declarado_por],
            "contribuicao_contestada",
            f"Seu pagamento em {conta.nome} foi contestado",
            f"O pagamento de R$ {pagamento.valor_declarado:.2f} da contribuição de "
            f"{contribuicao.competencia:%m/%Y} foi contestado: \"{pagamento.motivo}\". "
            f"Você pode declarar de novo depois de resolver.",
            f"/contas/{conta.id}",
            conta.id,
        )

    def _avisar_confirmacao(self, pagamento: PagamentoORM, quem_conferiu: UUID) -> None:
        contribuicao = pagamento.contribuicao
        if contribuicao.usuario_id == quem_conferiu:
            return
        conta = self.session.get(ContaORM, contribuicao.conta_id)
        notificacoes.notificar(
            self.session,
            [contribuicao.usuario_id],
            "contribuicao_confirmada",
            f"Pagamento confirmado em {conta.nome}",
            f"A tesouraria confirmou R$ {pagamento.valor_recebido:.2f} da contribuição de "
            f"{contribuicao.competencia:%m/%Y}.",
            f"/contas/{conta.id}",
            conta.id,
        )
