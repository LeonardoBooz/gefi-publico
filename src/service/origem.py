"""De onde vem e para onde vai o dinheiro: nada aparece do nada.

Regra (docs/origem-do-dinheiro.md): dinheiro que entra num caixa por
contribuição, ou que vai para um depósito de valor, tem um lançamento de
origem. Esse lançamento pode ser

- APONTADO pela pessoa: uma saída que ela já tem (lançada à mão ou vinda
  do extrato) passa a ser a origem; ou
- CRIADO pelo Gefi: a saída espelhada, quando ainda não há o que apontar.

O furo do segundo caminho é o extrato chegar depois com o mesmo débito.
Por isso o lançamento criado pelo Gefi fica marcado (ORIGENS_CONCILIAVEIS,
sem identificador externo) e a importação o ADOTA em vez de duplicar: ver
`conciliar`.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.orm.models import ORIGENS_CONCILIAVEIS
from src.orm.models import MovimentoDeposito as MovimentoORM
from src.orm.models import PagamentoContribuicao as PagamentoORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.service.erros import ConflitoError, NaoEncontradoError

# Até quantos dias de diferença entre o lançamento criado pelo Gefi e a
# linha do extrato ainda se considera o mesmo movimento. Pix cai na hora,
# mas a pessoa costuma declarar dias depois de pagar.
JANELA_CONCILIACAO = timedelta(days=7)
# Quão para trás procurar saídas que possam ser apontadas como origem.
JANELA_ORIGEM = timedelta(days=120)

_VINCULADORES: list = []


def vinculador(coluna):
    """Registra uma coluna que ocupa um lançamento como origem/destino.

    Cada recurso que vincula lançamentos (pagamento de contribuição,
    movimento de depósito) se registra aqui, e um lançamento ocupado por
    qualquer um deles não é oferecido nem aceito por outro.
    """
    _VINCULADORES.append(coluna)
    return coluna


vinculador(PagamentoORM.origem_id)
vinculador(PagamentoORM.transacao_id)
vinculador(MovimentoORM.transacao_id)
# A compra que concluiu um projeto também já tem dono.
vinculador(ProjetoORM.transacao_id)


def _ocupado(transacao_id):
    return [select(coluna).where(coluna == transacao_id).exists() for coluna in _VINCULADORES]


def ocupado(session: Session, transacao_id: UUID) -> bool:
    return any(session.scalar(select(condicao)) for condicao in _ocupado(transacao_id))


def livres(
    session: Session, conta_id: UUID, credito: bool, desde: datetime | None = None, limite: int = 30
) -> list[tuple[TransacaoORM, FinanceiraORM]]:
    """Lançamentos da conta, no sentido pedido, que ainda não são origem de nada."""
    filtro = [
        TransaoContaORM.conta_id == conta_id,
        FinanceiraORM.credito.is_(credito),
    ]
    if desde is not None:
        filtro.append(TransacaoORM.data_efetivacao >= desde)
    for coluna in _VINCULADORES:
        filtro.append(~select(coluna).where(coluna == TransacaoORM.id).exists())
    stmt = (
        select(TransacaoORM, FinanceiraORM)
        .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
        .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
        .where(*filtro)
        .order_by(TransacaoORM.data_efetivacao.desc())
        .limit(limite)
    )
    return [(t, f) for t, f in session.execute(stmt)]


def exigir_livre(session: Session, transacao_id: UUID, conta_id: UUID, credito: bool) -> FinanceiraORM:
    """Confere que o lançamento apontado pode ser a origem (ou o destino)."""
    conta_do_lancamento = session.scalar(
        select(TransaoContaORM.conta_id).where(TransaoContaORM.transacao_id == transacao_id)
    )
    financeira = session.scalar(select(FinanceiraORM).where(FinanceiraORM.transacao == transacao_id))
    # Lançamento de outra conta responde como inexistente: não confirma a
    # quem não tem acesso que ele existe.
    if conta_do_lancamento != conta_id or financeira is None:
        raise NaoEncontradoError("Lançamento não encontrado nesta conta")
    if financeira.credito != credito:
        raise ConflitoError("Aponte uma " + ("entrada." if credito else "saída."))
    if ocupado(session, transacao_id):
        raise ConflitoError("Esse lançamento já é a origem de outro movimento.")
    return financeira


def criar(
    session: Session,
    *,
    conta_id: UUID,
    usuario_id: UUID,
    descricao: str,
    valor: Decimal,
    credito: bool,
    data: datetime,
    origem: str,
) -> TransacaoORM:
    """O lançamento que o Gefi cria quando não há o que apontar."""
    transacao = TransacaoORM(
        descricao=descricao[:50], usuario_id=usuario_id, data_efetivacao=data, origem=origem
    )
    session.add(transacao)
    session.flush()
    session.add(FinanceiraORM(valor=valor, credito=credito, transacao=transacao.id))
    session.add(TransaoContaORM(transacao_id=transacao.id, conta_id=conta_id))
    return transacao


def conciliar(
    session: Session,
    conta_id: UUID,
    data: datetime,
    valor: Decimal,
    credito: bool,
    ja_adotados: set[UUID],
) -> TransacaoORM | None:
    """O lançamento criado pelo Gefi que corresponde a esta linha do extrato.

    Mesmo sentido, mesmo valor, data perto, ainda sem identificador
    externo. Entre vários, o de data mais próxima. `ja_adotados` evita que
    duas linhas iguais do mesmo extrato adotem o mesmo lançamento.
    """
    candidatos = session.execute(
        select(TransacaoORM)
        .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
        .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
        .where(
            TransaoContaORM.conta_id == conta_id,
            TransacaoORM.origem.in_(ORIGENS_CONCILIAVEIS),
            TransacaoORM.identificador_externo.is_(None),
            FinanceiraORM.credito.is_(credito),
            FinanceiraORM.valor == valor,
            TransacaoORM.data_efetivacao.between(data - JANELA_CONCILIACAO, data + JANELA_CONCILIACAO),
        )
    ).scalars()
    livres_ = [t for t in candidatos if t.id not in ja_adotados]
    if not livres_:
        return None
    return min(livres_, key=lambda t: abs(t.data_efetivacao - data))
