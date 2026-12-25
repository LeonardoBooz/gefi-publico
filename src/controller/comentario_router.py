from uuid import UUID

from fastapi import APIRouter, Response

from src.comentarios.esquemas import ComentarioCreate, ComentarioRead, DiscussaoRead, ReacaoCreate, ReacaoResumo
from src.orm.deps import SessionDep, UsuarioDep
from src.service.comentarios import ServiceComentarios

router = APIRouter(tags=["Comentários"])


def _rotas_do_item(plural: str, tipo: str, nome: str) -> None:
    """Lançamentos, decisões e projetos têm a mesma conversa, cada um no seu caminho."""

    @router.get(f"/{plural}/{{alvo_id}}/comentarios", name=f"comentarios_{tipo}")
    def discussao(alvo_id: UUID, session: SessionDep, usuario: UsuarioDep) -> DiscussaoRead:
        return ServiceComentarios(session).discussao(tipo, alvo_id, usuario.id)

    @router.post(f"/{plural}/{{alvo_id}}/comentarios", status_code=201, name=f"comentar_{tipo}")
    def comentar(alvo_id: UUID, dados: ComentarioCreate, session: SessionDep, usuario: UsuarioDep) -> ComentarioRead:
        return ServiceComentarios(session).comentar(tipo, alvo_id, dados, usuario.id)

    @router.post(f"/{plural}/{{alvo_id}}/reacoes", name=f"reagir_{tipo}")
    def reagir(alvo_id: UUID, dados: ReacaoCreate, session: SessionDep, usuario: UsuarioDep) -> list[ReacaoResumo]:
        return ServiceComentarios(session).reagir(tipo, alvo_id, dados.emoji, usuario.id)

    discussao.__doc__ = f"Os comentários {nome}, as reações e quem dá para mencionar."
    comentar.__doc__ = "Comenta. `@apelido` de um membro do caixa avisa a pessoa no sino."
    reagir.__doc__ = f"Põe a reação {nome}; se já estava, tira."


_rotas_do_item("transacoes", "transacao", "do lançamento")
_rotas_do_item("decisoes", "decisao", "da decisão")
_rotas_do_item("projetos", "projeto", "do projeto")


@router.put("/comentarios/{comentario_id}")
def editar(comentario_id: UUID, dados: ComentarioCreate, session: SessionDep, usuario: UsuarioDep) -> ComentarioRead:
    """Só quem escreveu edita."""
    return ServiceComentarios(session).editar(comentario_id, dados, usuario.id)


@router.delete("/comentarios/{comentario_id}", status_code=204)
def apagar(comentario_id: UUID, session: SessionDep, usuario: UsuarioDep) -> Response:
    """Quem escreveu, ou quem administra o caixa."""
    ServiceComentarios(session).apagar(comentario_id, usuario.id)
    return Response(status_code=204)


@router.post("/comentarios/{comentario_id}/reacoes")
def reagir_ao_comentario(
    comentario_id: UUID, dados: ReacaoCreate, session: SessionDep, usuario: UsuarioDep
) -> list[ReacaoResumo]:
    return ServiceComentarios(session).reagir_ao_comentario(comentario_id, dados.emoji, usuario.id)
