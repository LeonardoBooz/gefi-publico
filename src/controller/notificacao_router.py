from uuid import UUID

from fastapi import APIRouter, Response

from src.notificacao.esquemas import (
    Desinscricao,
    InscricaoCreate,
    NotificacoesRead,
    PreferenciasRead,
    PreferenciasUpdate,
)
from src.orm.deps import SessionDep, UsuarioDep
from src.service.notificacoes import ServiceNotificacoes

router = APIRouter(prefix="/notificacoes", tags=["Notificações"])


@router.get("/")
def minhas_notificacoes(session: SessionDep, usuario: UsuarioDep) -> NotificacoesRead:
    return ServiceNotificacoes(session).listar(usuario.id)


@router.post("/lidas", status_code=204)
def marcar_todas_lidas(session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceNotificacoes(session).marcar_todas(usuario.id)
    return Response(status_code=204)


@router.post("/{notificacao_id}/lida", status_code=204)
def marcar_lida(notificacao_id: UUID, session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceNotificacoes(session).marcar_lida(notificacao_id, usuario.id)
    return Response(status_code=204)


@router.get("/preferencias")
def preferencias(session: SessionDep, usuario: UsuarioDep) -> PreferenciasRead:
    return ServiceNotificacoes(session).preferencias(usuario.id)


@router.put("/preferencias")
def atualizar_preferencias(
    dados: PreferenciasUpdate, session: SessionDep, usuario: UsuarioDep
) -> PreferenciasRead:
    return ServiceNotificacoes(session).atualizar_preferencias(usuario.id, dados)


@router.post("/aparelhos")
def inscrever_aparelho(dados: InscricaoCreate, session: SessionDep, usuario: UsuarioDep) -> PreferenciasRead:
    """Este navegador passa a receber as notificações no aparelho."""
    return ServiceNotificacoes(session).inscrever(usuario.id, dados)


@router.post("/aparelhos/remover")
def desinscrever_aparelho(dados: Desinscricao, session: SessionDep, usuario: UsuarioDep) -> PreferenciasRead:
    return ServiceNotificacoes(session).desinscrever(usuario.id, dados.endpoint)
