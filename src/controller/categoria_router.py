from uuid import UUID

from fastapi import APIRouter

from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import (
    Permissao,
    garantir,
    garantir_acesso_a_categoria,
)
from src.service.categorias import ServiceCategorias
from src.transacao.categoria import CategoriaCreate, CategoriaRead, CategoriaUpdate

router = APIRouter(tags=["Categorias"])


@router.get("/contas/{conta_id}/categorias")
def listar_categorias(
    conta_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[CategoriaRead]:
    """As categorias próprias da conta mais as predefinições do sistema."""
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceCategorias(session).listar_da_conta(conta_id)


@router.post("/contas/{conta_id}/categorias", status_code=201)
def criar_categoria(
    conta_id: UUID,
    dados: CategoriaCreate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> CategoriaRead:
    """Qualquer membro cria.

    Classificar um lançamento é trabalho do dia a dia; exigir o
    administrador faria a pessoa desistir e deixar o lançamento sem
    categoria — justamente o que se quer evitar. Renomear e remover, que
    mexem no histórico de todo mundo, continuam com o administrador.
    """
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceCategorias(session).criar(conta_id, dados)


@router.put("/categorias/{categoria_id}")
def atualizar_categoria(
    categoria_id: UUID,
    dados: CategoriaUpdate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> CategoriaRead:
    garantir_acesso_a_categoria(
        session, categoria_id, usuario.id, Permissao.GERIR_CATEGORIAS
    )
    return ServiceCategorias(session).atualizar(categoria_id, dados)


@router.delete("/categorias/{categoria_id}", status_code=204)
def remover_categoria(
    categoria_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> None:
    garantir_acesso_a_categoria(
        session, categoria_id, usuario.id, Permissao.GERIR_CATEGORIAS
    )
    ServiceCategorias(session).remover(categoria_id)
