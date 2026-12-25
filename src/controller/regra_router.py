from uuid import UUID

from fastapi import APIRouter

from src.decisao.regra_decisao import RegraCreate, RegraRead, RegraUpdate
from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir
from src.service.regras import ServiceRegras

router = APIRouter(tags=["Regras de decisao"])


@router.get("/regras/predefinidas")
def listar_predefinidas(session: SessionDep, usuario: UsuarioDep) -> list[RegraRead]:
    """Regras do sistema, utilizáveis por qualquer conta."""
    return ServiceRegras(session).listar_predefinidas()


@router.get("/contas/{conta_id}/regras")
def listar_regras(
    conta_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[RegraRead]:
    """As regras próprias da conta mais as predefinições."""
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceRegras(session).listar_da_conta(conta_id)


@router.post("/contas/{conta_id}/regras", status_code=201)
def criar_regra(
    conta_id: UUID, regra: RegraCreate, session: SessionDep, usuario: UsuarioDep
) -> RegraRead:
    garantir(session, Permissao.GERIR_REGRAS, conta_id, usuario.id)
    return ServiceRegras(session).criar(conta_id, regra)


@router.get("/regras/{regra_id}")
def buscar_regra(
    regra_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> RegraRead:
    regra = ServiceRegras(session).buscar(regra_id)
    if regra.conta_id is not None:
        garantir(session, Permissao.VER_CONTA, regra.conta_id, usuario.id)
    return regra


@router.put("/regras/{regra_id}")
def atualizar_regra(
    regra_id: UUID, dados: RegraUpdate, session: SessionDep, usuario: UsuarioDep
) -> RegraRead:
    regra = ServiceRegras(session).buscar(regra_id)
    if regra.conta_id is not None:
        garantir(session, Permissao.GERIR_REGRAS, regra.conta_id, usuario.id)
    return ServiceRegras(session).atualizar(regra_id, dados)


@router.delete("/regras/{regra_id}", status_code=204)
def remover_regra(regra_id: UUID, session: SessionDep, usuario: UsuarioDep) -> None:
    regra = ServiceRegras(session).buscar(regra_id)
    if regra.conta_id is not None:
        garantir(session, Permissao.GERIR_REGRAS, regra.conta_id, usuario.id)
    ServiceRegras(session).remover(regra_id)
