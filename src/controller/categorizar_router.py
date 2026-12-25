from uuid import UUID

from fastapi import APIRouter

from src.categorizacao.esquemas import AplicadaRead, CategoriaAplicar, CategorizarRead, ResumoRead
from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir, garantir_acesso_a_transacao
from src.service.categorizar import ServiceCategorizar
from src.service.erros import NaoEncontradoError

router = APIRouter(tags=["Categorizar"])


@router.get("/contas/{conta_id}/categorizar")
def para_categorizar(conta_id: UUID, session: SessionDep, usuario: UsuarioDep) -> CategorizarRead:
    """Os lançamentos sem categoria, mais recentes primeiro, cada um com a sua sugestão."""
    garantir(session, Permissao.LANCAR, conta_id, usuario.id)
    return ServiceCategorizar(session).pendentes(conta_id)


@router.post("/contas/{conta_id}/categorizar/{transacao_id}")
def categorizar(
    conta_id: UUID, transacao_id: UUID, dados: CategoriaAplicar, session: SessionDep, usuario: UsuarioDep
) -> AplicadaRead:
    """Põe a categoria e devolve o progresso e as conquistas que isso destravou."""
    if garantir_acesso_a_transacao(session, transacao_id, usuario.id, Permissao.LANCAR) != conta_id:
        raise NaoEncontradoError(f"Transação {transacao_id} não encontrada")
    return ServiceCategorizar(session).aplicar(conta_id, transacao_id, dados.categoria_id, usuario.id)


@router.get("/categorizar/conquistas")
def minhas_conquistas(session: SessionDep, usuario: UsuarioDep) -> ResumoRead:
    return ServiceCategorizar(session).resumo(usuario.id)
