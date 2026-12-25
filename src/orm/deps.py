"""Dependências de requisição: banco, sessão autenticada e IP do cliente."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from src.autenticacao.sessao import OrigemSessao
from src.config import COOKIE_SESSAO, ORIGENS_PERMITIDAS
from src.orm.engine import SessionLocal
from src.orm.models import Sessao as SessaoORM
from src.orm.models import Usuario as UsuarioORM
from src.service.erros import CsrfInvalidoError, NaoAutenticadoError
from src.service.sessoes import ServiceSessoes

CABECALHO_CSRF = "X-CSRF-Token"

# RFC 9110 §9.2.1: estes não mudam estado, logo não precisam de prova de
# origem. Qualquer método fora da lista exige o token CSRF.
METODOS_SEGUROS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


SessionDep = Annotated[Session, Depends(get_session)]


def ip_do_cliente(request: Request) -> str:
    """IP de quem chamou, para o limite de requisições.

    Deliberadamente NÃO lê X-Forwarded-For na mão: o cabeçalho é forjável
    por quem fala direto com a aplicação, e confiar nele cegamente faz o
    limitador virar enfeite. Atrás de proxy reverso, quem precisa traduzir
    isso é o servidor — suba o uvicorn com --proxy-headers e
    --forwarded-allow-ips=<ip do proxy>, que ele preenche request.client.
    """
    return request.client.host if request.client else "desconhecido"


IpDep = Annotated[str, Depends(ip_do_cliente)]


def origem_da_requisicao(request: Request, ip: IpDep) -> OrigemSessao:
    """Marca de onde a sessão está sendo aberta, para o dono reconhecê-la."""
    return OrigemSessao(ip=ip, user_agent=request.headers.get("user-agent"))


OrigemDep = Annotated[OrigemSessao, Depends(origem_da_requisicao)]


def _conferir_origem(request: Request) -> None:
    """Barreira extra de CSRF: recusa origem estranha (RFC 6454).

    Ausência de Origin não reprova. Nem todo cliente o envia, e o token
    CSRF já basta sozinho — esta camada existe para o caso de o token
    vazar de alguma forma que não prevemos.
    """
    if not ORIGENS_PERMITIDAS:
        return

    origem = request.headers.get("origin")
    if origem is not None and origem not in ORIGENS_PERMITIDAS:
        raise CsrfInvalidoError("Origem não permitida")


def sessao_atual(
    request: Request, session: SessionDep
) -> tuple[SessaoORM, UsuarioORM]:
    """Autentica pelo cookie e cobra o token CSRF quando cabe.

    As duas coisas vêm juntas de propósito. O cookie é anexado pelo
    navegador em qualquer requisição para cá, inclusive nas disparadas por
    outro site; é o cabeçalho X-CSRF-Token que distingue uma da outra. Se
    um dia existir uma segunda porta de entrada (Bearer, para integrações),
    ela precisa de uma dependência própria — aceitar cookie sem conferir o
    CSRF em algum caminho anula a defesa em todos os outros.
    """
    token = request.cookies.get(COOKIE_SESSAO)
    if not token:
        raise NaoAutenticadoError("Sessão ausente")

    servico = ServiceSessoes(session)
    sessao, usuario = servico.resolver(token)

    if request.method not in METODOS_SEGUROS:
        _conferir_origem(request)
        servico.validar_csrf(sessao, request.headers.get(CABECALHO_CSRF))

    return sessao, usuario


SessaoDep = Annotated[tuple[SessaoORM, UsuarioORM], Depends(sessao_atual)]


def usuario_atual(atual: SessaoDep) -> UsuarioORM:
    return atual[1]


UsuarioDep = Annotated[UsuarioORM, Depends(usuario_atual)]
