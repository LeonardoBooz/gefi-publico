from uuid import UUID

from fastapi import APIRouter, Response

from src.anexos.esquemas import AnexoCreate, AnexoRead
from src.cofre.esquemas import ArquivoCifrado, ChaveDeArquivo, ConteudoRead, Destinatario
from src.exemplos.servico import recusar_no_exemplo
from src.orm.deps import SessionDep, UsuarioDep
from src.service.anexos import ServiceAnexos

router = APIRouter(tags=["Anexos"])


def _sem_imagem_no_exemplo(usuario, dados: AnexoCreate) -> None:
    # Imagem vai para o disco; no exemplo, que some em duas horas, links e
    # vídeos bastam para experimentar.
    if dados.tipo in ("imagem", "documento"):
        recusar_no_exemplo(usuario, "enviar arquivos")


@router.get("/decisoes/{decisao_id}/anexos")
def anexos_da_decisao(decisao_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[AnexoRead]:
    return ServiceAnexos(session).da_decisao(decisao_id, usuario.id)


@router.post("/decisoes/{decisao_id}/anexos", status_code=201)
def anexar_na_decisao(
    decisao_id: UUID, dados: AnexoCreate, session: SessionDep, usuario: UsuarioDep
) -> AnexoRead:
    _sem_imagem_no_exemplo(usuario, dados)
    return ServiceAnexos(session).anexar_na_decisao(decisao_id, dados, usuario.id)


@router.get("/projetos/{projeto_id}/anexos")
def anexos_do_projeto(projeto_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[AnexoRead]:
    return ServiceAnexos(session).do_projeto(projeto_id, usuario.id)


@router.post("/projetos/{projeto_id}/anexos", status_code=201)
def anexar_no_projeto(
    projeto_id: UUID, dados: AnexoCreate, session: SessionDep, usuario: UsuarioDep
) -> AnexoRead:
    _sem_imagem_no_exemplo(usuario, dados)
    return ServiceAnexos(session).anexar_no_projeto(projeto_id, dados, usuario.id)


@router.get("/contas/{conta_id}/pagamentos/{pagamento_id}/anexos")
def comprovantes_do_pagamento(
    conta_id: UUID, pagamento_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[AnexoRead]:
    """Só quem pagou e a tesouraria: costuma trazer dados bancários."""
    return ServiceAnexos(session).do_pagamento(conta_id, pagamento_id, usuario.id)


@router.post("/contas/{conta_id}/pagamentos/{pagamento_id}/anexos", status_code=201)
def anexar_comprovante(
    conta_id: UUID, pagamento_id: UUID, dados: AnexoCreate, session: SessionDep, usuario: UsuarioDep
) -> AnexoRead:
    _sem_imagem_no_exemplo(usuario, dados)
    return ServiceAnexos(session).anexar_no_pagamento(conta_id, pagamento_id, dados, usuario.id)


@router.get("/transacoes/{transacao_id}/anexos")
def anexos_da_transacao(transacao_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[AnexoRead]:
    return ServiceAnexos(session).da_transacao(transacao_id, usuario.id)


@router.post("/transacoes/{transacao_id}/anexos", status_code=201)
def anexar_na_transacao(
    transacao_id: UUID, dados: AnexoCreate, session: SessionDep, usuario: UsuarioDep
) -> AnexoRead:
    """O comprovante: foto do recibo, nota fiscal em PDF, print do Pix."""
    _sem_imagem_no_exemplo(usuario, dados)
    return ServiceAnexos(session).anexar_na_transacao(transacao_id, dados, usuario.id)


@router.delete("/anexos/{anexo_id}", status_code=204)
def remover_anexo(anexo_id: UUID, session: SessionDep, usuario: UsuarioDep) -> Response:
    ServiceAnexos(session).remover(anexo_id, usuario.id)
    return Response(status_code=204)


@router.get("/anexos/{anexo_id}/conteudo")
def conteudo_do_anexo(anexo_id: UUID, session: SessionDep, usuario: UsuarioDep) -> ConteudoRead:
    """Os bytes CIFRADOS e a chave do arquivo cifrada para quem pediu.

    Quem decifra é o navegador, com a chave privada da pessoa. O servidor
    confere o acesso a cada leitura, mas mesmo entregando os bytes a
    alguém de fora, sem a chave eles não abrem.
    """
    return ServiceAnexos(session).conteudo(anexo_id, usuario.id)


@router.post("/anexos/{anexo_id}/chaves")
def repassar_chaves(
    anexo_id: UUID, chaves: list[ChaveDeArquivo], session: SessionDep, usuario: UsuarioDep
) -> AnexoRead:
    """Quem abre o arquivo entrega a chave dele a autorizados que chegaram depois."""
    return ServiceAnexos(session).repassar(anexo_id, chaves, usuario.id)


@router.post("/anexos/{anexo_id}/cifrar")
def cifrar_anexo_antigo(
    anexo_id: UUID, arquivo: ArquivoCifrado, session: SessionDep, usuario: UsuarioDep
) -> AnexoRead:
    """Imagem de antes do cofre: volta cifrada e a cópia aberta sai do disco."""
    return ServiceAnexos(session).cifrar_legado(anexo_id, arquivo, usuario.id)


@router.get("/decisoes/{decisao_id}/anexos/destinatarios")
def destinatarios_da_decisao(decisao_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[Destinatario]:
    """Para quem cifrar um arquivo novo: os autorizados e suas chaves públicas."""
    return ServiceAnexos(session).destinatarios_da_decisao(decisao_id, usuario.id)


@router.get("/projetos/{projeto_id}/anexos/destinatarios")
def destinatarios_do_projeto(projeto_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[Destinatario]:
    return ServiceAnexos(session).destinatarios_do_projeto(projeto_id, usuario.id)


@router.get("/transacoes/{transacao_id}/anexos/destinatarios")
def destinatarios_da_transacao(
    transacao_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[Destinatario]:
    return ServiceAnexos(session).destinatarios_da_transacao(transacao_id, usuario.id)


@router.get("/contas/{conta_id}/pagamentos/{pagamento_id}/anexos/destinatarios")
def destinatarios_do_pagamento(
    conta_id: UUID, pagamento_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[Destinatario]:
    return ServiceAnexos(session).destinatarios_do_pagamento(conta_id, pagamento_id, usuario.id)
