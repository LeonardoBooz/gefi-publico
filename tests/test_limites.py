"""Limite de requisições: 429 com Retry-After (RFC 6585 §4)."""

from src.config import (
    LIMITE_CADASTRO_IP,
    LIMITE_EMAIL_CONTA,
    LIMITE_LOGIN_CONTA,
)

ERRADA = {"email": "ana@gefi.dev", "senha": "chuteAqui123"}


def test_login_repetido_leva_429(client, usuario_confirmado, com_limites):
    tentativas, _ = LIMITE_LOGIN_CONTA
    for _ in range(tentativas):
        client.post("/auth/login", json=ERRADA)

    resposta = client.post("/auth/login", json=ERRADA)

    assert resposta.status_code == 429
    assert resposta.json()["codigo"] == "limite_excedido"


def test_429_diz_quando_tentar_de_novo(client, usuario_confirmado, com_limites):
    """Retry-After (RFC 9110 §10.2.3): sem ele o cliente só pode chutar."""
    tentativas, _ = LIMITE_LOGIN_CONTA
    for _ in range(tentativas + 1):
        resposta = client.post("/auth/login", json=ERRADA)

    assert int(resposta.headers["retry-after"]) > 0


def test_limite_de_login_nao_denuncia_cadastro(
    client, usuario_confirmado, com_limites
):
    """Contar só contas reais faria o 429 revelar quais e-mails existem."""
    tentativas, _ = LIMITE_LOGIN_CONTA
    for _ in range(tentativas + 1):
        existente = client.post("/auth/login", json=ERRADA)
    for _ in range(tentativas + 1):
        inexistente = client.post(
            "/auth/login", json={"email": "zzz@gefi.dev", "senha": "chute123456"}
        )

    assert existente.status_code == inexistente.status_code == 429


def test_login_certo_zera_a_cota_da_conta(
    client, usuario_confirmado, com_limites
):
    """Quem acerta a senha não é o alvo do limite: entrar de vários
    dispositivos seguidos não pode dar 429."""
    tentativas, _ = LIMITE_LOGIN_CONTA
    certa = {"email": "ana@gefi.dev", "senha": "senhaforte123"}

    for _ in range(tentativas + 3):
        assert client.post("/auth/login", json=certa).status_code == 200


def test_erros_antes_do_acerto_nao_contam_depois(
    client, usuario_confirmado, com_limites
):
    tentativas, _ = LIMITE_LOGIN_CONTA
    certa = {"email": "ana@gefi.dev", "senha": "senhaforte123"}
    for _ in range(tentativas - 1):
        client.post("/auth/login", json=ERRADA)

    assert client.post("/auth/login", json=certa).status_code == 200
    # A cota voltou ao zero, então ainda há espaço para errar de novo.
    assert client.post("/auth/login", json=ERRADA).status_code == 401


def test_contas_diferentes_nao_dividem_o_contador(
    client, usuario_confirmado, com_limites
):
    tentativas, _ = LIMITE_LOGIN_CONTA
    for _ in range(tentativas + 1):
        client.post("/auth/login", json=ERRADA)

    outra = client.post(
        "/auth/login", json={"email": "outra@gefi.dev", "senha": "chute123456"}
    )

    assert outra.status_code == 401


def test_pedido_de_redefinicao_tem_teto(client, usuario_confirmado, com_limites):
    """Sem limite, o endpoint é um canhão de e-mail apontado para a vítima."""
    tentativas, _ = LIMITE_EMAIL_CONTA
    for _ in range(tentativas):
        client.post("/auth/senha/esquecida", json={"email": "ana@gefi.dev"})

    resposta = client.post(
        "/auth/senha/esquecida", json={"email": "ana@gefi.dev"}
    )

    assert resposta.status_code == 429


def test_cadastro_em_massa_tem_teto(client, com_limites):
    tentativas, _ = LIMITE_CADASTRO_IP
    corpo = {
        "nome": "Teste",
        "ultimo_nome": "Silva",
        "email": "",
        "senha": "senhaforte123",
    }
    for indice in range(tentativas):
        client.post("/usuarios/", json={**corpo, "email": f"u{indice}@gefi.dev"})

    resposta = client.post(
        "/usuarios/", json={**corpo, "email": "estourou@gefi.dev"}
    )

    assert resposta.status_code == 429


def test_contador_e_compartilhado_entre_conexoes(
    client, usuario_confirmado, com_limites
):
    """O contador vive no banco justamente para valer entre workers."""
    from fastapi.testclient import TestClient

    from src.main import app

    tentativas, _ = LIMITE_LOGIN_CONTA
    for _ in range(tentativas):
        client.post("/auth/login", json=ERRADA)

    outro_processo = TestClient(app)
    resposta = outro_processo.post("/auth/login", json=ERRADA)

    assert resposta.status_code == 429
