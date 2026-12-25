import datetime
from uuid import UUID

from fastapi import APIRouter, Query

from src.contas.contribuicoes import (
    ContribuicaoRead,
    OrigemPossivel,
    PagamentoConfirmar,
    PagamentoContestar,
    PagamentoCreate,
    PagamentoRead,
)
from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir
from src.service.contribuicoes import ServiceContribuicoes

router = APIRouter(tags=["Contribuições"])


@router.get("/contas/{conta_id}/contribuicoes")
def quadro_do_mes(
    conta_id: UUID,
    session: SessionDep,
    usuario: UsuarioDep,
    competencia: datetime.date | None = Query(
        default=None, description="Qualquer dia do mês desejado. Padrão: o mês corrente."
    ),
) -> list[ContribuicaoRead]:
    """Todos do mês: quem pagou, quem falta. Visível a todo membro."""
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceContribuicoes(session).quadro(conta_id, competencia)


@router.get("/contas/{conta_id}/contribuicoes/minhas")
def minhas_contribuicoes(
    conta_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[ContribuicaoRead]:
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceContribuicoes(session).minhas(conta_id, usuario.id)


@router.post("/contas/{conta_id}/contribuicoes/{contribuicao_id}/pagamentos", status_code=201)
def pagar(
    conta_id: UUID,
    contribuicao_id: UUID,
    dados: PagamentoCreate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> PagamentoRead:
    """Declara o próprio pagamento; a tesouraria também registra o dos outros.

    A porta pede só VER_CONTA: quem pode pagar o quê depende de quem deve
    a contribuição, e isso o serviço confere.
    """
    membro = garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceContribuicoes(session).pagar(conta_id, contribuicao_id, dados, membro)


@router.get("/contas/{conta_id}/contribuicoes/{contribuicao_id}/origens")
def origens_possiveis(
    conta_id: UUID, contribuicao_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[OrigemPossivel]:
    """Saídas da própria conta pessoal que podem ter pago esta cobrança."""
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceContribuicoes(session).origens_possiveis(conta_id, contribuicao_id, usuario.id)


@router.get("/contas/{conta_id}/pagamentos")
def fila_a_confirmar(
    conta_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[PagamentoRead]:
    """Declarações esperando a tesouraria."""
    garantir(session, Permissao.MOVIMENTAR, conta_id, usuario.id)
    return ServiceContribuicoes(session).fila(conta_id)


@router.post("/contas/{conta_id}/pagamentos/{pagamento_id}/confirmar")
def confirmar_pagamento(
    conta_id: UUID,
    pagamento_id: UUID,
    dados: PagamentoConfirmar,
    session: SessionDep,
    usuario: UsuarioDep,
) -> PagamentoRead:
    """Confere com o extrato e gera a entrada no caixa."""
    garantir(session, Permissao.MOVIMENTAR, conta_id, usuario.id)
    return ServiceContribuicoes(session).confirmar(conta_id, pagamento_id, dados, usuario.id)


@router.post("/contas/{conta_id}/pagamentos/{pagamento_id}/contestar")
def contestar_pagamento(
    conta_id: UUID,
    pagamento_id: UUID,
    dados: PagamentoContestar,
    session: SessionDep,
    usuario: UsuarioDep,
) -> PagamentoRead:
    garantir(session, Permissao.MOVIMENTAR, conta_id, usuario.id)
    return ServiceContribuicoes(session).contestar(conta_id, pagamento_id, dados, usuario.id)
