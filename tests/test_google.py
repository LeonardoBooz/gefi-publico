"""Vinculação de conta pelo Google.

A verificação criptográfica é substituída por um retorno fixo; a decisão de
vincular — que é a parte sensível — roda de verdade. Nenhum teste aqui
precisa de GOOGLE_CLIENT_ID nem de rede.
"""

import pytest
from sqlalchemy import select

from src.autenticacao.sessao import LoginRequest
from src.orm.models import IdentidadeExterna, Usuario
from src.security import hash_senha
from src.service import sessoes as modulo_sessoes
from src.service.erros import (
    EmailNaoConfirmadoError,
    IndisponivelError,
    NaoAutenticadoError,
)
from src.service.google import IdentidadeGoogle, verificar_id_token
from src.service.sessoes import ServiceSessoes
from src.service.verificacao_email import ServiceVerificacaoEmail


@pytest.fixture
def google(monkeypatch):
    """Faz `verificar_id_token` devolver a identidade que o teste pedir."""

    def configurar(sub: str, email: str, nome="Joao", sobrenome="Silva"):
        monkeypatch.setattr(
            modulo_sessoes,
            "verificar_id_token",
            lambda _credencial: IdentidadeGoogle(
                sub=sub,
                email=email,
                email_verificado_no_google=True,
                nome=nome,
                sobrenome=sobrenome,
            ),
        )

    return configurar


def test_sem_client_id_configurado_o_endpoint_avisa(client, monkeypatch):
    monkeypatch.setattr("src.service.google.GOOGLE_CLIENT_ID", None)

    with pytest.raises(IndisponivelError):
        verificar_id_token("qualquer")


def test_email_desconhecido_cria_conta_sem_senha(session, google):
    google("sub-1", "novo@gefi.dev")

    with pytest.raises(EmailNaoConfirmadoError):
        ServiceSessoes(session).login_google("fake")

    usuario = session.scalars(
        select(Usuario).where(Usuario.email == "novo@gefi.dev")
    ).one()
    assert usuario.senha is None
    assert usuario.email_verificado is False
    assert len(usuario.identidades) == 1


def test_conta_so_google_nao_entra_por_senha(session, google):
    google("sub-1", "novo@gefi.dev")
    with pytest.raises(EmailNaoConfirmadoError):
        ServiceSessoes(session).login_google("fake")

    with pytest.raises(NaoAutenticadoError):
        ServiceSessoes(session).login(
            LoginRequest(email="novo@gefi.dev", senha="qualquercoisa")
        )


def test_mesmo_sub_nao_duplica_usuario(session, google):
    servico = ServiceSessoes(session)
    google("sub-1", "novo@gefi.dev")
    with pytest.raises(EmailNaoConfirmadoError):
        servico.login_google("fake")

    usuario = session.scalars(
        select(Usuario).where(Usuario.email == "novo@gefi.dev")
    ).one()
    verificacao = ServiceVerificacaoEmail(session)
    verificacao.confirmar(verificacao.emitir(usuario))

    assert servico.login_google("fake")[0].token

    assert len(list(session.scalars(select(Usuario)))) == 1
    assert len(list(session.scalars(select(IdentidadeExterna)))) == 1


def test_email_ja_confirmado_vincula_e_preserva_a_senha(
    session, google, usuario_confirmado
):
    senha_antes = usuario_confirmado.senha
    google("sub-2", usuario_confirmado.email)

    assert ServiceSessoes(session).login_google("fake")[0].token

    session.refresh(usuario_confirmado)
    assert usuario_confirmado.senha == senha_antes
    assert len(usuario_confirmado.identidades) == 1
    assert ServiceSessoes(session).login(
        LoginRequest(email=usuario_confirmado.email, senha="senhaforte123")
    )[0].token


def test_email_nao_confirmado_descarta_a_senha_ao_vincular(session, google):
    """Impede tomada de conta: cadastro não comprovado perde a senha."""
    vitima = Usuario(
        nome="Caio",
        ultimo_nome="Melo",
        email="alvo@gefi.dev",
        apelido="caio.melo",
        senha=hash_senha("senhaDoAtacante1"),
        email_verificado=False,
    )
    session.add(vitima)
    session.commit()

    google("sub-3", "alvo@gefi.dev")
    with pytest.raises(EmailNaoConfirmadoError):
        ServiceSessoes(session).login_google("fake")

    session.refresh(vitima)
    assert vitima.senha is None
    with pytest.raises(NaoAutenticadoError):
        ServiceSessoes(session).login(
            LoginRequest(email="alvo@gefi.dev", senha="senhaDoAtacante1")
        )


def test_config_do_botao_sem_client_id(client, monkeypatch):
    """Sem GOOGLE_CLIENT_ID o frontend esconde o botão em vez de quebrar."""
    from src import config

    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", None)
    assert client.get("/auth/google/config").json() == {"client_id": None}


def test_config_do_botao_com_client_id(client, monkeypatch):
    from src import config

    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "123.apps.googleusercontent.com")
    resposta = client.get("/auth/google/config")
    assert resposta.status_code == 200
    assert resposta.json() == {"client_id": "123.apps.googleusercontent.com"}
