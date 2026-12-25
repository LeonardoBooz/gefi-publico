from uuid import UUID

from fastapi import APIRouter, Response

from src.autenticacao.cookies import abrir_sessao, fechar_sessao
from src.autenticacao.sessao import (
    AlteracaoSenhaRequest,
    ConfirmacaoRequest,
    GoogleLoginRequest,
    LoginRequest,
    RedefinicaoRequest,
    ReenvioRequest,
    SessaoRead,
)
from src import config
from src.config import LIMITE_EMAIL_IP, LIMITE_LOGIN_IP
from src.contas.usuario import UsuarioRead
from src.orm.deps import (
    IpDep,
    OrigemDep,
    SessaoDep,
    SessionDep,
    UsuarioDep,
)
from src.service.limites import consumir
from src.service.senhas import ServiceSenhas
from src.service.sessoes import ServiceSessoes
from src.service.verificacao_email import ServiceVerificacaoEmail

router = APIRouter(prefix="/auth", tags=["Autenticacao"])


@router.post("/login")
def login(
    dados: LoginRequest,
    resposta: Response,
    session: SessionDep,
    ip: IpDep,
    origem: OrigemDep,
) -> UsuarioRead:
    """Abre a sessão e a entrega em cookie, nunca no corpo da resposta.

    Fora do corpo, a credencial não passa por log de aplicação, histórico
    de ferramenta nem armazenamento do navegador acessível a JavaScript.
    """
    consumir(session, "login:ip", ip, LIMITE_LOGIN_IP)

    emitida, usuario = ServiceSessoes(session, origem).login(dados)
    abrir_sessao(resposta, emitida.token, emitida.csrf)
    return UsuarioRead.model_validate(usuario)


@router.get("/google/config")
def config_google() -> dict[str, str | None]:
    """O client id que o botão do Google precisa, ou nulo se desligado.

    Vem da API, e não embutido no build do frontend: assim a mesma imagem
    serve a qualquer ambiente, e o GOOGLE_CLIENT_ID do .env é a única
    fonte. Não é segredo — o Google o expõe na própria página de login.
    """
    return {"client_id": config.GOOGLE_CLIENT_ID}


@router.post("/google")
def login_google(
    dados: GoogleLoginRequest,
    resposta: Response,
    session: SessionDep,
    ip: IpDep,
    origem: OrigemDep,
) -> UsuarioRead:
    """Recebe o ID Token do Google Identity Services e abre sessão local.

    O Google autentica uma vez; daí em diante vale a nossa sessão. O ID
    Token é consumido aqui e descartado — ele nunca vira credencial de
    sessão, que é o erro clássico de quem integra OIDC.
    """
    consumir(session, "login:ip", ip, LIMITE_LOGIN_IP)

    emitida, usuario = ServiceSessoes(session, origem).login_google(
        dados.credential, dados.convite
    )
    abrir_sessao(resposta, emitida.token, emitida.csrf)
    return UsuarioRead.model_validate(usuario)


@router.post("/email/confirmar")
def confirmar_email(dados: ConfirmacaoRequest, session: SessionDep) -> UsuarioRead:
    usuario = ServiceVerificacaoEmail(session).confirmar(dados.token)
    return UsuarioRead.model_validate(usuario)


@router.get("/email/confirmar")
def confirmar_email_por_link(token: str, session: SessionDep) -> UsuarioRead:
    """Mesma confirmação, para o link clicável do e-mail.

    É o único GET que muda estado, e só por causa do link no e-mail. O que
    o torna aceitável: o token é de uso único e a mudança é idempotente.
    """
    usuario = ServiceVerificacaoEmail(session).confirmar(token)
    return UsuarioRead.model_validate(usuario)


@router.post("/email/reenviar", status_code=202)
def reenviar_confirmacao(
    dados: ReenvioRequest, session: SessionDep, ip: IpDep
) -> dict[str, str]:
    """Responde sempre igual, exista ou não o cadastro."""
    consumir(session, "email:ip", ip, LIMITE_EMAIL_IP)
    ServiceVerificacaoEmail(session).reenviar(dados.email)
    return {"detail": "Se houver cadastro pendente, o link foi reenviado"}


@router.post("/senha/esquecida", status_code=202)
def pedir_redefinicao(
    dados: ReenvioRequest, session: SessionDep, ip: IpDep
) -> dict[str, str]:
    """Envia o link de redefinição. Responde igual exista ou não a conta."""
    consumir(session, "email:ip", ip, LIMITE_EMAIL_IP)
    ServiceVerificacaoEmail(session).pedir_redefinicao(dados.email)
    return {"detail": "Se houver conta com senha, o link foi enviado"}


@router.post("/senha/redefinir")
def redefinir_senha(
    dados: RedefinicaoRequest, resposta: Response, session: SessionDep
) -> UsuarioRead:
    """Troca a senha, destrava a conta e derruba TODAS as sessões.

    Todas mesmo, inclusive a de quem está redefinindo: quem chega por aqui
    provou posse do e-mail, não necessariamente estava logado, e o cenário
    que justifica o fluxo é justamente o de conta possivelmente invadida.
    """
    usuario = ServiceVerificacaoEmail(session).redefinir_senha(
        dados.token, dados.nova_senha
    )
    ServiceSessoes(session).encerrar_todas(usuario.id)
    fechar_sessao(resposta)
    return UsuarioRead.model_validate(usuario)


@router.post("/senha/alterar", status_code=204)
def alterar_senha(
    dados: AlteracaoSenhaRequest,
    resposta: Response,
    atual: SessaoDep,
    session: SessionDep,
) -> None:
    """Troca a senha de quem já está dentro, exigindo a senha atual.

    Derruba os outros dispositivos e rotaciona a sessão de quem trocou:
    mudança de privilégio é exatamente o momento em que rotacionar o
    identificador vale a pena.
    """
    sessao, usuario = atual
    emitida = ServiceSenhas(session).alterar(sessao, usuario, dados)
    abrir_sessao(resposta, emitida.token, emitida.csrf)


@router.post("/logout", status_code=204)
def logout(resposta: Response, atual: SessaoDep, session: SessionDep) -> None:
    """Revoga no banco e só então pede ao navegador que apague o cookie.

    A ordem importa: apagar o cookie é pedido ao cliente, a revogação é o
    que de fato encerra a sessão.
    """
    sessao, _ = atual
    ServiceSessoes(session).encerrar_por_id(sessao.id)
    fechar_sessao(resposta)


@router.get("/eu")
def eu(usuario: UsuarioDep) -> UsuarioRead:
    return UsuarioRead.model_validate(usuario)


# --- sessões concorrentes ------------------------------------------------


@router.get("/sessoes")
def listar_sessoes(atual: SessaoDep, session: SessionDep) -> list[SessaoRead]:
    """Os dispositivos com sessão aberta, com a atual marcada.

    Serve para o dono responder "isto fui eu?" e cortar o que não
    reconhecer — sem precisar trocar a senha para derrubar tudo.
    """
    sessao, usuario = atual
    return [
        SessaoRead.model_validate(viva).model_copy(
            update={"atual": viva.id == sessao.id}
        )
        for viva in ServiceSessoes(session).listar(usuario.id)
    ]


@router.delete("/sessoes/{sessao_id}", status_code=204)
def encerrar_sessao(
    sessao_id: UUID,
    resposta: Response,
    atual: SessaoDep,
    session: SessionDep,
) -> None:
    """Derruba um dispositivo específico.

    Encerrar a própria sessão por aqui é permitido e equivale a um logout,
    então os cookies também vão embora.
    """
    sessao, usuario = atual
    ServiceSessoes(session).encerrar_uma(usuario.id, sessao_id)
    if sessao_id == sessao.id:
        fechar_sessao(resposta)


@router.post("/sessoes/encerrar-outras")
def encerrar_outras_sessoes(
    atual: SessaoDep, session: SessionDep
) -> dict[str, int]:
    """Derruba todos os outros dispositivos e mantém este."""
    sessao, usuario = atual
    derrubadas = ServiceSessoes(session).encerrar_todas(
        usuario.id, exceto=sessao.id
    )
    return {"encerradas": derrubadas}
