"""Cadastro e confirmação de e-mail."""

from sqlalchemy import select

from src.orm.models import TokenEmail, Usuario

NOVO = {
    "nome": "Carla",
    "ultimo_nome": "Dias",
    "email": "carla@gefi.dev",
    "senha": "senhaforte123",
}


def test_cadastro_cria_usuario_nao_confirmado(client):
    resposta = client.post("/usuarios/", json=NOVO)

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["email_verificado"] is False
    assert "senha" not in corpo


def test_cadastro_rejeita_email_duplicado(client):
    client.post("/usuarios/", json=NOVO)

    assert client.post("/usuarios/", json=NOVO).status_code == 409


def test_cadastro_rejeita_senha_curta(client):
    assert client.post("/usuarios/", json={**NOVO, "senha": "123"}).status_code == 422


def test_login_bloqueado_ate_confirmar(client):
    client.post("/usuarios/", json=NOVO)

    resposta = client.post(
        "/auth/login", json={"email": NOVO["email"], "senha": NOVO["senha"]}
    )

    assert resposta.status_code == 403
    assert resposta.json()["codigo"] == "email_nao_confirmado"


def test_confirmacao_libera_o_login(client, session):
    client.post("/usuarios/", json=NOVO)
    token = _token_de_confirmacao(session, NOVO["email"])

    assert client.post("/auth/email/confirmar", json={"token": token}).status_code == 200

    resposta = client.post(
        "/auth/login", json={"email": NOVO["email"], "senha": NOVO["senha"]}
    )
    assert resposta.status_code == 200


def test_token_de_confirmacao_nao_serve_duas_vezes(client, session):
    client.post("/usuarios/", json=NOVO)
    token = _token_de_confirmacao(session, NOVO["email"])

    client.post("/auth/email/confirmar", json={"token": token})

    assert client.post("/auth/email/confirmar", json={"token": token}).status_code == 404


def test_token_invalido_e_recusado(client):
    assert client.post("/auth/email/confirmar", json={"token": "xxx"}).status_code == 404


def test_trocar_email_exige_nova_confirmacao(client, autenticado, usuario_confirmado):
    resposta = client.put(
        f"/usuarios/{usuario_confirmado.id}",
        json={"email": "outro@gefi.dev"},
        headers=autenticado,
    )

    assert resposta.status_code == 200
    assert resposta.json()["email_verificado"] is False

    login = client.post(
        "/auth/login", json={"email": "outro@gefi.dev", "senha": "senhaforte123"}
    )
    assert login.status_code == 403


def test_reenvio_nao_revela_se_o_email_existe(client):
    client.post("/usuarios/", json=NOVO)

    existente = client.post("/auth/email/reenviar", json={"email": NOVO["email"]})
    inexistente = client.post(
        "/auth/email/reenviar", json={"email": "ninguem@gefi.dev"}
    )

    assert existente.status_code == inexistente.status_code == 202
    assert existente.json() == inexistente.json()


def test_nome_com_hifen_e_apostrofo_e_aceito(client):
    """Nomes que chegam do Google não podem ser barrados pelo regex."""
    resposta = client.post(
        "/usuarios/",
        json={**NOVO, "nome": "Anne-Marie", "ultimo_nome": "O'Brien"},
    )

    assert resposta.status_code == 201


def _token_de_confirmacao(session, email: str) -> str:
    """O hash é o que fica no banco, então recupera-se pelo log de e-mail.

    Aqui é mais direto emitir um token novo pelo serviço, que devolve o
    valor em claro.
    """
    from src.service.verificacao_email import ServiceVerificacaoEmail

    usuario = session.scalars(select(Usuario).where(Usuario.email == email)).one()
    return ServiceVerificacaoEmail(session).emitir(usuario)


def test_emitir_token_invalida_os_anteriores(client, session):
    client.post("/usuarios/", json=NOVO)
    primeiro = _token_de_confirmacao(session, NOVO["email"])
    segundo = _token_de_confirmacao(session, NOVO["email"])

    assert client.post("/auth/email/confirmar", json={"token": primeiro}).status_code == 404
    assert client.post("/auth/email/confirmar", json={"token": segundo}).status_code == 200

    pendentes = session.scalars(
        select(TokenEmail).where(TokenEmail.usado_em.is_(None))
    ).all()
    assert pendentes == []
