"""Empresas por domínio e contas vinculadas. Desenho em docs/entidades.md."""

from uuid import UUID

from fastapi import APIRouter, Response

from src.autenticacao.cookies import abrir_sessao
from src.config import LIMITE_EMAIL_IP
from src.entidades.esquemas import (
    AcessoEmLote,
    AcessoResultado,
    CaixaAnexar,
    CaixaDaEntidade,
    ChaveApiCreate,
    ChaveApiCriada,
    ChaveApiRead,
    EntidadeCreate,
    EntidadeRead,
    MembroDaEntidade,
    MembroDaEntidadeUpdate,
    MinhaEntidadeRead,
    TrocaRead,
    VinculoConfirmar,
    VinculoCreate,
    VinculoRead,
)
from src.orm.deps import IpDep, SessaoDep, SessionDep, UsuarioDep
from src.orm.models import Usuario as UsuarioORM
from src.service.entidades import ServiceEntidades
from src.service.erros import NaoEncontradoError, ProibidoError
from src.service.limites import consumir
from src.service.sessoes import ServiceSessoes

router = APIRouter(prefix="/entidades", tags=["Empresas"])


@router.get("/minha")
def minha(session: SessionDep, usuario: UsuarioDep) -> MinhaEntidadeRead:
    """A empresa do meu domínio de e-mail, se houver, e se posso criá-la."""
    return ServiceEntidades(session).minha(usuario)


@router.post("/", status_code=201)
def criar(dados: EntidadeCreate, session: SessionDep, usuario: UsuarioDep) -> EntidadeRead:
    """Cria a empresa do domínio do meu e-mail. Vale depois de provar o DNS."""
    return ServiceEntidades(session).criar(dados, usuario)


@router.post("/{entidade_id}/verificar")
def verificar(entidade_id: UUID, session: SessionDep, usuario: UsuarioDep) -> EntidadeRead:
    """Confere o registro TXT `_gefi.<domínio>`."""
    return ServiceEntidades(session).verificar(entidade_id, usuario)


@router.get("/{entidade_id}/membros")
def membros(entidade_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[MembroDaEntidade]:
    return ServiceEntidades(session).membros(entidade_id, usuario)


@router.put("/{entidade_id}/membros/{membro_id}")
def decidir(
    entidade_id: UUID, membro_id: UUID, dados: MembroDaEntidadeUpdate, session: SessionDep, usuario: UsuarioDep
) -> MembroDaEntidade:
    """Aprovar, recusar, suspender ou mudar o papel."""
    return ServiceEntidades(session).decidir(entidade_id, membro_id, dados, usuario)


@router.get("/{entidade_id}/caixas")
def caixas(entidade_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[CaixaDaEntidade]:
    """Os caixas da empresa e quem tem acesso a cada um."""
    return ServiceEntidades(session).caixas(entidade_id, usuario)


@router.post("/{entidade_id}/caixas")
def anexar_caixa(entidade_id: UUID, dados: CaixaAnexar, session: SessionDep, usuario: UsuarioDep) -> list[CaixaDaEntidade]:
    """Entrega à empresa um caixa que eu administro."""
    return ServiceEntidades(session).anexar_caixa(entidade_id, dados.conta_id, usuario)


@router.delete("/{entidade_id}/caixas/{conta_id}", status_code=204)
def soltar_caixa(entidade_id: UUID, conta_id: UUID, session: SessionDep, usuario: UsuarioDep) -> None:
    ServiceEntidades(session).soltar_caixa(entidade_id, conta_id, usuario)


@router.put("/{entidade_id}/caixas/{conta_id}/acesso")
def acesso(
    entidade_id: UUID, conta_id: UUID, dados: AcessoEmLote, session: SessionDep, usuario: UsuarioDep
) -> AcessoResultado:
    """Dá e tira acesso de várias pessoas da empresa de uma vez."""
    return ServiceEntidades(session).acesso(entidade_id, conta_id, dados, usuario)


@router.get("/{entidade_id}/chaves")
def chaves(entidade_id: UUID, session: SessionDep, usuario: UsuarioDep) -> list[ChaveApiRead]:
    return ServiceEntidades(session).chaves(entidade_id, usuario)


@router.post("/{entidade_id}/chaves", status_code=201)
def criar_chave(entidade_id: UUID, dados: ChaveApiCreate, session: SessionDep, usuario: UsuarioDep) -> ChaveApiCriada:
    """A chave aparece inteira só nesta resposta."""
    return ServiceEntidades(session).criar_chave(entidade_id, dados, usuario)


@router.delete("/{entidade_id}/chaves/{chave_id}", status_code=204)
def revogar_chave(entidade_id: UUID, chave_id: UUID, session: SessionDep, usuario: UsuarioDep) -> None:
    ServiceEntidades(session).revogar_chave(entidade_id, chave_id, usuario)


# --- contas vinculadas ---------------------------------------------------


@router.get("/vinculos")
def vinculos(session: SessionDep, usuario: UsuarioDep) -> list[VinculoRead]:
    """As contas corporativas ligadas a esta conta pessoal."""
    return ServiceEntidades(session).vinculos(usuario)


@router.post("/vinculos", status_code=202)
def pedir_vinculo(dados: VinculoCreate, session: SessionDep, usuario: UsuarioDep, ip: IpDep) -> None:
    """Manda um link ao e-mail corporativo. Abra-o logado nesta conta."""
    consumir(session, "email:ip", ip, LIMITE_EMAIL_IP)
    ServiceEntidades(session).pedir_vinculo(usuario, str(dados.email))


@router.post("/vinculos/confirmar")
def confirmar_vinculo(dados: VinculoConfirmar, session: SessionDep, usuario: UsuarioDep) -> VinculoRead:
    return ServiceEntidades(session).confirmar_vinculo(dados.token, usuario)


@router.delete("/vinculos/{vinculo_id}", status_code=204)
def desfazer(vinculo_id: UUID, session: SessionDep, usuario: UsuarioDep) -> None:
    ServiceEntidades(session).desfazer(usuario, vinculo_id)


@router.post("/vinculos/{vinculo_id}/entrar")
def entrar(vinculo_id: UUID, resposta: Response, session: SessionDep, atual: SessaoDep) -> TrocaRead:
    """Troca para a conta corporativa sem digitar a senha dela."""
    sessao, usuario = atual
    destino = ServiceEntidades(session).destino_da_troca(usuario, vinculo_id)
    emitida = ServiceSessoes(session).trocar(sessao, destino, veio_de=usuario.id)
    abrir_sessao(resposta, emitida.token, emitida.csrf)
    return TrocaRead(usuario_id=destino.id, email=destino.email, pode_voltar=True)


@router.get("/sessao")
def sessao_atual(session: SessionDep, atual: SessaoDep) -> TrocaRead:
    """Se esta sessão veio da troca de conta, e portanto pode voltar."""
    sessao, usuario = atual
    pessoal = session.get(UsuarioORM, sessao.veio_de) if sessao.veio_de else None
    return TrocaRead(usuario_id=usuario.id, email=usuario.email,
                     pode_voltar=pessoal is not None and ServiceEntidades(session).pode_voltar(usuario, pessoal),
                     voltar_para=pessoal.email if pessoal else None)


@router.post("/voltar")
def voltar(resposta: Response, session: SessionDep, atual: SessaoDep) -> TrocaRead:
    """Volta à conta pessoal. Só numa sessão aberta pela troca: a conta
    corporativa por si não tem caminho até a pessoal."""
    sessao, usuario = atual
    pessoal = session.get(UsuarioORM, sessao.veio_de) if sessao.veio_de else None
    if pessoal is None or not ServiceEntidades(session).pode_voltar(usuario, pessoal):
        raise NaoEncontradoError("Esta sessão não veio de uma conta vinculada")
    if pessoal.conta_excluida or not pessoal.conta_ativa:
        raise ProibidoError("A conta pessoal não está mais ativa")
    emitida = ServiceSessoes(session).trocar(sessao, pessoal, veio_de=None)
    abrir_sessao(resposta, emitida.token, emitida.csrf)
    return TrocaRead(usuario_id=pessoal.id, email=pessoal.email, pode_voltar=False)
