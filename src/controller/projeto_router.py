from uuid import UUID

from fastapi import APIRouter, Query

from src.decisao.projeto import (
    ProjetoConcluir,
    ProjetoCreate,
    ProjetoRead,
    ProjetoUpdate,
    ReservaCreate,
    ReservaRead,
    ReservaResultado,
)
from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir
from src.service.projetos import ServiceProjetos

router = APIRouter(tags=["Projetos"])


@router.get("/contas/{conta_id}/projetos")
def listar_projetos(
    conta_id: UUID,
    session: SessionDep,
    usuario: UsuarioDep,
    situacao: str | None = Query(default=None),
) -> list[ProjetoRead]:
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceProjetos(session).listar(conta_id, situacao)


@router.post("/contas/{conta_id}/projetos", status_code=201)
def criar_projeto(
    conta_id: UUID, projeto: ProjetoCreate, session: SessionDep, usuario: UsuarioDep
) -> ProjetoRead:
    membro = garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceProjetos(session).criar(conta_id, projeto, membro.id)


@router.get("/projetos/{projeto_id}")
def buscar_projeto(
    projeto_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> ProjetoRead:
    projeto = ServiceProjetos(session).buscar(projeto_id)
    garantir(session, Permissao.VER_CONTA, projeto.conta_id, usuario.id)
    return projeto


@router.put("/projetos/{projeto_id}")
def atualizar_projeto(
    projeto_id: UUID,
    dados: ProjetoUpdate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> ProjetoRead:
    projeto = ServiceProjetos(session).buscar(projeto_id)
    garantir(session, Permissao.MOVIMENTAR, projeto.conta_id, usuario.id)
    return ServiceProjetos(session).atualizar(projeto_id, dados)


@router.post("/projetos/{projeto_id}/concluir")
def concluir_projeto(
    projeto_id: UUID,
    dados: ProjetoConcluir,
    session: SessionDep,
    usuario: UsuarioDep,
) -> ProjetoRead:
    """Registra a compra: gera o débito, ou anexa um já importado."""
    projeto = ServiceProjetos(session).buscar(projeto_id)
    # Concluir move dinheiro, então passa pela política de débito da conta.
    garantir(session, Permissao.MOVIMENTAR, projeto.conta_id, usuario.id)
    return ServiceProjetos(session).concluir(projeto_id, dados, usuario.id)


@router.post("/projetos/{projeto_id}/cancelar")
def cancelar_projeto(
    projeto_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> ProjetoRead:
    projeto = ServiceProjetos(session).buscar(projeto_id)
    garantir(session, Permissao.MOVIMENTAR, projeto.conta_id, usuario.id)
    return ServiceProjetos(session).cancelar(projeto_id)


@router.get("/projetos/{projeto_id}/reservas")
def listar_reservas(
    projeto_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[ReservaRead]:
    """Histórico do que entrou e saiu do projeto, de quem e por quê."""
    projeto = ServiceProjetos(session).buscar(projeto_id)
    garantir(session, Permissao.VER_CONTA, projeto.conta_id, usuario.id)
    return ServiceProjetos(session).listar_reservas(projeto_id)


@router.post("/projetos/{projeto_id}/reservas", status_code=201)
def reservar(
    projeto_id: UUID, dados: ReservaCreate, session: SessionDep, usuario: UsuarioDep
) -> ReservaResultado:
    """Reserva ou libera dinheiro do projeto, direto, sem assembleia.

    Acima do limite do caixa, em vez de reservar abre uma votação e
    devolve o id dela. Quem não é da tesouraria segue podendo pedir
    dinheiro para um projeto do jeito antigo: propondo uma decisão.
    """
    projeto = ServiceProjetos(session).buscar(projeto_id)
    membro = garantir(session, Permissao.MOVIMENTAR, projeto.conta_id, usuario.id)
    return ServiceProjetos(session).reservar(projeto_id, dados, membro)
