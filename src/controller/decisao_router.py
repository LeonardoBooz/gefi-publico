from uuid import UUID

from fastapi import APIRouter, Query

from src.decisao.decisao import (
    DecisaoCreate,
    DecisaoRead,
    ResultadoRead,
    VotoCreate,
    VotoRead,
)
from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir
from src.service.decisoes import ServiceDecisoes

router = APIRouter(tags=["Decisoes"])


@router.get("/contas/{conta_id}/decisoes")
def listar_decisoes(
    conta_id: UUID,
    session: SessionDep,
    usuario: UsuarioDep,
    situacao: str | None = Query(default=None),
) -> list[DecisaoRead]:
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceDecisoes(session).listar(conta_id, situacao, para=usuario.id)


@router.post("/contas/{conta_id}/decisoes", status_code=201)
def propor_decisao(
    conta_id: UUID, decisao: DecisaoCreate, session: SessionDep, usuario: UsuarioDep
) -> DecisaoRead:
    membro = garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceDecisoes(session).propor(
        conta_id, decisao, membro.id, para=usuario.id
    )


@router.get("/decisoes/{decisao_id}")
def buscar_decisao(
    decisao_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> DecisaoRead:
    decisao = ServiceDecisoes(session).buscar(decisao_id, para=usuario.id)
    garantir(session, Permissao.VER_CONTA, decisao.conta_id, usuario.id)
    return decisao


@router.post("/decisoes/{decisao_id}/votos")
def votar(
    decisao_id: UUID, voto: VotoCreate, session: SessionDep, usuario: UsuarioDep
) -> list[VotoRead]:
    """Voto por ordem de preferência. Votar de novo substitui o anterior."""
    decisao = ServiceDecisoes(session).buscar(decisao_id)
    garantir(session, Permissao.VER_CONTA, decisao.conta_id, usuario.id)
    return ServiceDecisoes(session).votar(decisao_id, voto, usuario.id)


@router.get("/decisoes/{decisao_id}/votos")
def listar_votos(
    decisao_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[VotoRead]:
    """Em votação anônima devolve quem votou, sem revelar em quê."""
    decisao = ServiceDecisoes(session).buscar(decisao_id)
    garantir(session, Permissao.VER_CONTA, decisao.conta_id, usuario.id)
    return ServiceDecisoes(session).listar_votos(decisao_id)


@router.post("/decisoes/{decisao_id}/apurar")
def apurar(
    decisao_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> ResultadoRead:
    """Apura o resultado e, se a regra validar, aprova e reserva o valor."""
    decisao = ServiceDecisoes(session).buscar(decisao_id)
    garantir(session, Permissao.VER_CONTA, decisao.conta_id, usuario.id)
    return ServiceDecisoes(session).apurar(decisao_id)
