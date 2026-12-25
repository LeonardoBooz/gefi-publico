from uuid import UUID

from fastapi import APIRouter, Query, Response

from src.depositos.esquemas import (
    DepositoCreate,
    DepositoRead,
    DepositoUpdate,
    LancamentoLivre,
    MovimentoCreate,
    Reconhecidos,
)
from src.orm.deps import SessionDep, UsuarioDep
from src.service.depositos import ServiceDepositos

router = APIRouter(tags=["Depósitos"])


@router.get("/depositos")
def meus_depositos(session: SessionDep, usuario: UsuarioDep) -> list[DepositoRead]:
    """Os depósitos de todas as contas da pessoa, abertos primeiro."""
    return ServiceDepositos(session).listar(usuario.id)


@router.post("/contas/{conta_id}/depositos", status_code=201)
def criar_deposito(
    conta_id: UUID, dados: DepositoCreate, session: SessionDep, usuario: UsuarioDep
) -> DepositoRead:
    return ServiceDepositos(session).criar(conta_id, dados, usuario.id)


@router.get("/contas/{conta_id}/depositos/lancamentos-livres")
def lancamentos_livres(
    conta_id: UUID,
    session: SessionDep,
    usuario: UsuarioDep,
    credito: bool = Query(description="true para resgate (entradas), false para aporte (saídas)."),
) -> list[LancamentoLivre]:
    """Lançamentos recentes da conta que ainda não são origem de nada."""
    return ServiceDepositos(session).livres(conta_id, credito, usuario.id)


@router.get("/depositos/{deposito_id}")
def ver_deposito(deposito_id: UUID, session: SessionDep, usuario: UsuarioDep) -> DepositoRead:
    return ServiceDepositos(session).buscar(deposito_id, usuario.id)


@router.put("/depositos/{deposito_id}")
def atualizar_deposito(
    deposito_id: UUID, dados: DepositoUpdate, session: SessionDep, usuario: UsuarioDep
) -> DepositoRead:
    return ServiceDepositos(session).atualizar(deposito_id, dados, usuario.id)


@router.post("/depositos/{deposito_id}/reconhecer")
def reconhecer_no_extrato(deposito_id: UUID, session: SessionDep, usuario: UsuarioDep) -> Reconhecidos:
    """Vincula os lançamentos já existentes que contêm o texto do depósito."""
    return ServiceDepositos(session).reconhecer(deposito_id, usuario.id)


@router.post("/depositos/{deposito_id}/movimentos", status_code=201)
def movimentar_deposito(
    deposito_id: UUID, dados: MovimentoCreate, session: SessionDep, usuario: UsuarioDep
) -> DepositoRead:
    return ServiceDepositos(session).movimentar(deposito_id, dados, usuario.id)


@router.delete("/depositos/{deposito_id}/movimentos/{movimento_id}")
def desfazer_movimento(
    deposito_id: UUID, movimento_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> DepositoRead:
    return ServiceDepositos(session).desfazer(deposito_id, movimento_id, usuario.id)


@router.post("/depositos/{deposito_id}/encerrar")
def encerrar_deposito(deposito_id: UUID, session: SessionDep, usuario: UsuarioDep) -> DepositoRead:
    return ServiceDepositos(session).encerrar(deposito_id, usuario.id)


@router.delete("/depositos/{deposito_id}", status_code=204)
def excluir_deposito(deposito_id: UUID, session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceDepositos(session).excluir(deposito_id, usuario.id)
    return Response(status_code=204)
