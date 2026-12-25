from uuid import UUID

from fastapi import APIRouter, Response

from src import config
from src.alertas.esquemas import (
    AgendaRead,
    AlertaCreate,
    AlertaRead,
    AlertaUpdate,
    ModeloDeAlerta,
    PrepararCreate,
    TarefaUpdate,
)
from src.orm.deps import SessionDep, UsuarioDep
from src.service.alertas import MODELOS, ServiceAlertas
from src.service.erros import NaoEncontradoError

router = APIRouter(prefix="/alertas", tags=["Alertas"])


@router.get("/modelos")
def modelos() -> list[ModeloDeAlerta]:
    """Os alertas prontos: aniversário, fatura, viagem… Cada um já vem com avisos e tarefas."""
    return MODELOS


@router.get("/")
def listar(session: SessionDep, usuario: UsuarioDep) -> list[AlertaRead]:
    """Os alertas das minhas contas, os próximos primeiro."""
    return ServiceAlertas(session).listar(usuario.id)


@router.post("/", status_code=201)
def criar(dados: AlertaCreate, session: SessionDep, usuario: UsuarioDep) -> AlertaRead:
    return ServiceAlertas(session).criar(dados, usuario.id)


# A agenda vem antes de /{alerta_id}: senão "agenda" seria lido como id.
@router.get("/agenda")
def ver_agenda(session: SessionDep, usuario: UsuarioDep) -> AgendaRead:
    return ServiceAlertas(session).agenda(usuario)


@router.post("/agenda", status_code=201)
def criar_agenda(session: SessionDep, usuario: UsuarioDep) -> AgendaRead:
    """Gera o endereço secreto (.ics) para assinar no Google Agenda. Gerar de novo invalida o anterior."""
    return ServiceAlertas(session).criar_agenda(usuario, config.API_PUBLICA_URL)


@router.delete("/agenda", status_code=204)
def desligar_agenda(session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceAlertas(session).desligar_agenda(usuario)
    return Response(status_code=204)


@router.get("/agenda/{segredo}.ics", include_in_schema=False)
def agenda_ics(segredo: str, session: SessionDep) -> Response:
    """Aberto de propósito: quem busca é o Google Agenda. O segredo é a chave."""
    corpo = ServiceAlertas(session).agenda_por_segredo(segredo)
    if corpo is None:
        raise NaoEncontradoError("Agenda não encontrada")
    return Response(
        corpo,
        media_type="text/calendar; charset=utf-8",
        headers={"Cache-Control": "private, max-age=900", "X-Robots-Tag": "noindex"},
    )


@router.get("/{alerta_id}")
def buscar(alerta_id: UUID, session: SessionDep, usuario: UsuarioDep) -> AlertaRead:
    return ServiceAlertas(session).buscar(alerta_id, usuario.id)


@router.put("/{alerta_id}")
def atualizar(alerta_id: UUID, dados: AlertaUpdate, session: SessionDep, usuario: UsuarioDep) -> AlertaRead:
    return ServiceAlertas(session).atualizar(alerta_id, dados, usuario.id)


@router.delete("/{alerta_id}", status_code=204)
def apagar(alerta_id: UUID, session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceAlertas(session).apagar(alerta_id, usuario.id)
    return Response(status_code=204)


@router.put("/{alerta_id}/tarefas/{indice}")
def marcar_tarefa(alerta_id: UUID, indice: int, dados: TarefaUpdate, session: SessionDep,
                  usuario: UsuarioDep) -> AlertaRead:
    return ServiceAlertas(session).marcar_tarefa(alerta_id, indice, dados.feito, usuario.id)


@router.post("/{alerta_id}/preparar")
def preparar(alerta_id: UUID, dados: PrepararCreate, session: SessionDep, usuario: UsuarioDep) -> AlertaRead:
    """Cria o projeto onde guardar o dinheiro do alerta."""
    return ServiceAlertas(session).preparar(alerta_id, dados.valor, usuario.id)
