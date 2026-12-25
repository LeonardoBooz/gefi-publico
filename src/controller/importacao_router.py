from uuid import UUID

from fastapi import APIRouter

from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir
from src.service.importacao import ServiceImportacao
from src.transacao.importacao import (
    ArquivoImportadoRead,
    ImportacaoCreate,
    ImportacaoPrevia,
)

router = APIRouter(tags=["Importacao"])


@router.get("/contas/{conta_id}/importacoes")
def listar_importacoes(
    conta_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[ArquivoImportadoRead]:
    """Os extratos já importados nesta conta, do mais recente."""
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceImportacao(session).listar(conta_id)


@router.post("/contas/{conta_id}/importacoes/previa")
def previa_importacao(
    conta_id: UUID,
    dados: ImportacaoCreate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> ImportacaoPrevia:
    """O que entraria, sem gravar nada. Qualquer membro pode olhar."""
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    servico = ServiceImportacao(session)
    return servico.previa(conta_id, usuario.id, servico.ler(dados))


@router.post("/contas/{conta_id}/importacoes", status_code=201)
def importar_extrato(
    conta_id: UUID,
    dados: ImportacaoCreate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> ArquivoImportadoRead:
    """Grava as linhas novas e registra o arquivo.

    Importar é movimentar dinheiro, então passa pela mesma política de
    lançamento que o lançamento manual — dos DOIS lados, se o extrato tem
    entradas e saídas. A porta de membro vem antes de ler o arquivo: quem
    não participa da conta leva 404 sem nem saber se o arquivo era válido.
    """
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    servico = ServiceImportacao(session)
    lido = servico.ler(dados)
    garantir(session, Permissao.LANCAR, conta_id, usuario.id)
    return servico.importar(conta_id, usuario.id, lido)
