from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Query, Response

from src.orm.deps import SessionDep, UsuarioDep
from src.painel.esquemas import PainelAnualRead
from src.painel.fechamento_esquemas import FechamentoCreate, FechamentoRead, MesFechado
from src.painel.retrospectiva_esquemas import RetrospectivaRead
from src.service.fechamento import ServiceFechamento
from src.service.painel import FUSO, ServicePainel
from src.service.retrospectiva import ServiceRetrospectiva

router = APIRouter(prefix="/painel", tags=["Painel"])


@router.get("/anual")
def painel_anual(
    session: SessionDep,
    usuario: UsuarioDep,
    ano: int | None = Query(default=None, ge=2000, le=2100),
    contas: list[UUID] | None = Query(default=None, description="Sem nenhuma: todas as minhas contas."),
) -> PainelAnualRead:
    """O ano inteiro das contas escolhidas, mês a mês, com a projeção até dezembro."""
    return ServicePainel(session).anual(usuario.id, ano or datetime.now(FUSO).year, contas)


@router.get("/retrospectiva")
def retrospectiva(
    session: SessionDep,
    usuario: UsuarioDep,
    ano: int | None = Query(default=None, ge=2000, le=2100),
    contas: list[UUID] | None = Query(default=None, description="Sem nenhuma: todas as minhas contas."),
) -> RetrospectivaRead:
    """O ano das contas escolhidas em destaques; em ano que ainda corre, até hoje."""
    return ServiceRetrospectiva(session).do_ano(usuario.id, ano or datetime.now(FUSO).year, contas)


@router.get("/fechamento")
def fechamento_do_mes(
    session: SessionDep,
    usuario: UsuarioDep,
    mes: date | None = Query(default=None, description="Qualquer dia do mês; sem ele, o mês anterior."),
    contas: list[UUID] | None = Query(default=None, description="Sem nenhuma: todas as minhas contas."),
) -> FechamentoRead:
    """O roteiro para fechar o mês: o que falta resolver, o resumo e a nota."""
    if mes is None:
        hoje = datetime.now(FUSO).date().replace(day=1)
        mes = (hoje.replace(year=hoje.year - 1, month=12) if hoje.month == 1 else hoje.replace(month=hoje.month - 1))
    return ServiceFechamento(session).do_mes(usuario, mes, contas)


@router.put("/fechamento/{mes}")
def fechar_mes(mes: date, dados: FechamentoCreate, session: SessionDep, usuario: UsuarioDep) -> MesFechado:
    """Marca o mês como fechado, com a nota do que fica. Fechar de novo só troca a nota."""
    return ServiceFechamento(session).fechar(usuario, mes, dados)


@router.delete("/fechamento/{mes}", status_code=204)
def reabrir_mes(mes: date, session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceFechamento(session).reabrir(usuario, mes)
    return Response(status_code=204)
