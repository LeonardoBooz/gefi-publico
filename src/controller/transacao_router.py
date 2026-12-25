import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import (
    Permissao,
    garantir,
    garantir_acesso_a_transacao,
)
from src.service.transacoes import ServiceTransacoes
from src.transacao.filtros import FiltroTransacoes, ResumoTransacoes
from src.transacao.transacao import TransacaoCreate, TransacaoRead, TransacaoUpdate

router = APIRouter(prefix="/transacoes", tags=["Transacoes"])


def recortar(
    session: SessionDep,
    usuario: UsuarioDep,
    conta_id: UUID | None = Query(default=None),
    categoria_id: UUID | None = Query(default=None),
    credito: bool | None = Query(
        default=None, description="True só entradas, False só saídas"
    ),
    desde: datetime.date | None = Query(default=None),
    ate: datetime.date | None = Query(default=None),
) -> FiltroTransacoes:
    """Filtros da lista e do resumo, montados uma vez só.

    A dependência compartilhada garante que os dois endpoints enxerguem o
    mesmo recorte: um total que não bate com a lista é pior do que não
    mostrar total nenhum.

    `visivel_para` nunca vem do cliente — é sempre quem está autenticado.
    """
    if conta_id is not None:
        garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)

    return FiltroTransacoes(
        conta_id=conta_id,
        categoria_id=categoria_id,
        credito=credito,
        desde=desde,
        ate=ate,
        visivel_para=usuario.id,
    )


RecorteDep = Annotated[FiltroTransacoes, Depends(recortar)]


@router.get("/")
def listar_transacoes(
    session: SessionDep,
    filtro: RecorteDep,
    limite: int = Query(default=100, ge=1, le=500),
    deslocamento: int = Query(default=0, ge=0),
) -> list[TransacaoRead]:
    """Sem `conta_id`, devolve as transações de todas as contas do usuário."""
    return ServiceTransacoes(session).listar(
        limite=limite, deslocamento=deslocamento, filtro=filtro
    )


@router.get("/resumo")
def resumir_transacoes(
    session: SessionDep, filtro: RecorteDep
) -> ResumoTransacoes:
    """Quanto o recorte atual soma, sem paginar.

    É o que dá sentido a filtrar por categoria: "Alimentação em setembro"
    sem o total é só uma lista mais curta.
    """
    return ServiceTransacoes(session).resumir(filtro)


@router.get("/{transacao_id}")
def buscar_transacao(
    transacao_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> TransacaoRead:
    garantir_acesso_a_transacao(session, transacao_id, usuario.id)
    return ServiceTransacoes(session).buscar(transacao_id)


@router.post("/", status_code=201)
def criar_transacao(
    transacao: TransacaoCreate, session: SessionDep, usuario: UsuarioDep
) -> TransacaoRead:
    garantir(
        session,
        Permissao.LANCAR,
        transacao.conta_id,
        usuario.id,
    )
    return ServiceTransacoes(session).criar(transacao, usuario_id=usuario.id)


@router.put("/{transacao_id}")
def atualizar_transacao(
    transacao_id: UUID,
    transacao: TransacaoUpdate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> TransacaoRead:
    # Editar é lançar de novo: mesma regra de quem cria.
    garantir_acesso_a_transacao(session, transacao_id, usuario.id, Permissao.LANCAR)
    return ServiceTransacoes(session).atualizar(transacao_id, transacao, usuario.id)


@router.delete("/{transacao_id}", status_code=204)
def remover_transacao(
    transacao_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> None:
    garantir_acesso_a_transacao(session, transacao_id, usuario.id, Permissao.LANCAR)
    ServiceTransacoes(session).remover(transacao_id)
