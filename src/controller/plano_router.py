from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Query, Response

from src.orm.deps import SessionDep, UsuarioDep
from src.painel.planos_esquemas import PlanoDaContaRead, PlanoUpdate
from src.service.painel import FUSO
from src.service.planos import ServicePlanos

router = APIRouter(prefix="/contas/{conta_id}/plano", tags=["Plano do ano"])

Ano = Query(default=None, ge=2000, le=2100)


def _ano(ano: int | None) -> int:
    return ano or datetime.now(FUSO).year


@router.get("")
def ver_plano(conta_id: UUID, session: SessionDep, usuario: UsuarioDep, ano: int | None = Ano) -> PlanoDaContaRead:
    """Cada categoria da conta: plano, realizado, ritmo até dezembro e sugestão."""
    return ServicePlanos(session).ver(conta_id, _ano(ano), usuario.id)


@router.put("/{categoria_id}", status_code=204)
def definir_plano(conta_id: UUID, categoria_id: UUID, dados: PlanoUpdate, session: SessionDep,
                  usuario: UsuarioDep, ano: int | None = Ano) -> Response:
    ServicePlanos(session).definir(conta_id, categoria_id, _ano(ano), dados.valor, usuario.id)
    return Response(status_code=204)


@router.delete("/{categoria_id}", status_code=204)
def remover_plano(conta_id: UUID, categoria_id: UUID, session: SessionDep, usuario: UsuarioDep,
                  ano: int | None = Ano) -> Response:
    ServicePlanos(session).remover(conta_id, categoria_id, _ano(ano), usuario.id)
    return Response(status_code=204)
