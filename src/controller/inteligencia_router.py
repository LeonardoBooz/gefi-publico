from uuid import UUID

from fastapi import APIRouter, Query, Response

from src import config
from src.inteligencia.esquemas import (
    ConversaCreate,
    ConversaRead,
    ConversaResumo,
    DispensarInsight,
    InsightRead,
    MensagemRead,
    PerguntaCreate,
    ProvedorRead,
)
from src.inteligencia.servico import ServiceInteligencia
from src.orm.deps import SessionDep, UsuarioDep
from src.service import limites

router = APIRouter(prefix="/inteligencia", tags=["Inteligência"])


@router.get("/insights")
def listar_insights(
    session: SessionDep,
    usuario: UsuarioDep,
    conta_id: UUID | None = Query(default=None, description="Só deste caixa."),
) -> list[InsightRead]:
    """Observações e sugestões calculadas agora, sem as que a pessoa dispensou."""
    return ServiceInteligencia(session).insights(usuario.id, conta_id)


@router.post("/insights/dispensados", status_code=204)
def dispensar_insight(dados: DispensarInsight, session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceInteligencia(session).dispensar(usuario.id, dados.chave)
    return Response(status_code=204)


@router.get("/provedores")
def listar_provedores(session: SessionDep, usuario: UsuarioDep) -> list[ProvedorRead]:
    """De onde vêm as respostas: o que está ativo, o que dá para ligar e o que vem aí."""
    return ServiceInteligencia(session).provedores(usuario.id)


@router.post("/ia", status_code=204)
def ligar_ia(session: SessionDep, usuario: UsuarioDep) -> Response:
    """A pessoa aceita que perguntas e dados consultados vão à Anthropic."""
    ServiceInteligencia(session).ligar_ia(usuario.id)
    return Response(status_code=204)


@router.delete("/ia", status_code=204)
def desligar_ia(session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceInteligencia(session).desligar_ia(usuario.id)
    return Response(status_code=204)


@router.get("/conversas")
def listar_conversas(session: SessionDep, usuario: UsuarioDep) -> list[ConversaResumo]:
    return ServiceInteligencia(session).listar(usuario.id)


@router.post("/conversas", status_code=201)
def criar_conversa(dados: ConversaCreate, session: SessionDep, usuario: UsuarioDep) -> ConversaRead:
    return ServiceInteligencia(session).criar(usuario.id, dados.conta_id)


@router.get("/conversas/{conversa_id}")
def buscar_conversa(conversa_id: UUID, session: SessionDep, usuario: UsuarioDep) -> ConversaRead:
    return ServiceInteligencia(session).buscar(usuario.id, conversa_id)


@router.delete("/conversas/{conversa_id}", status_code=204)
def apagar_conversa(conversa_id: UUID, session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceInteligencia(session).apagar(usuario.id, conversa_id)
    return Response(status_code=204)


@router.post("/conversas/{conversa_id}/mensagens", status_code=201)
def perguntar(
    conversa_id: UUID, dados: PerguntaCreate, session: SessionDep, usuario: UsuarioDep
) -> list[MensagemRead]:
    """Grava a pergunta e a resposta do Gefi, e devolve as duas."""
    limites.consumir(session, "pergunta", str(usuario.id), config.LIMITE_PERGUNTA_USUARIO)
    return ServiceInteligencia(session).perguntar(usuario.id, conversa_id, dados.texto)
