"""Ciclo de vida da sessão: cookie, deslize do prazo, CSRF e revogação."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.config import (
    COOKIE_CSRF,
    COOKIE_SESSAO,
    SESSAO_DURACAO_MINUTOS,
)
from src.main import app
from src.orm.models import Sessao, agora
from src.security import hash_token

from tests.conftest import entrar

CREDENCIAL = {"email": "ana@gefi.dev", "senha": "senhaforte123"}


def test_login_entrega_a_sessao_no_cookie_e_nao_no_corpo(
    client, usuario_confirmado
):
    resposta = client.post("/auth/login", json=CREDENCIAL)

    assert resposta.status_code == 200
    assert COOKIE_SESSAO in resposta.cookies
    # A credencial não pode aparecer no corpo: de lá ela vai para log,
    # histórico de ferramenta e armazenamento acessível a JavaScript.
    assert "token" not in resposta.json()
    assert resposta.json()["email"] == CREDENCIAL["email"]


def test_cookie_de_sessao_e_httponly_e_o_de_csrf_nao(client, usuario_confirmado):
    """A assimetria é o desenho: um é credencial, o outro é prova de origem."""
    resposta = client.post("/auth/login", json=CREDENCIAL)

    enviados = resposta.headers.get_list("set-cookie")
    sessao = next(c for c in enviados if c.startswith(COOKIE_SESSAO))
    csrf = next(c for c in enviados if c.startswith(COOKIE_CSRF))

    assert "HttpOnly" in sessao
    assert "HttpOnly" not in csrf
    for cookie in (sessao, csrf):
        assert "SameSite=lax" in cookie.replace("samesite", "SameSite")
        assert "Path=/" in cookie


def test_resposta_de_auth_nao_vai_para_cache(client, usuario_confirmado):
    resposta = client.post("/auth/login", json=CREDENCIAL)

    assert resposta.headers["cache-control"] == "no-store"


def test_cabecalhos_de_seguranca_acompanham_a_resposta(client):
    resposta = client.get("/auth/eu")

    assert resposta.headers["x-content-type-options"] == "nosniff"
    assert resposta.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in resposta.headers["content-security-policy"]


def test_senha_errada_e_email_inexistente_dao_a_mesma_resposta(
    client, usuario_confirmado
):
    errada = client.post("/auth/login", json={**CREDENCIAL, "senha": "outra1234567"})
    inexistente = client.post(
        "/auth/login", json={"email": "zzz@gefi.dev", "senha": "outra1234567"}
    )

    assert errada.status_code == inexistente.status_code == 401
    assert errada.json() == inexistente.json()


def test_token_em_claro_nao_vai_para_o_banco(client, session, usuario_confirmado):
    client.post("/auth/login", json=CREDENCIAL)
    token = client.cookies[COOKIE_SESSAO]

    em_claro = session.scalar(
        select(func.count()).select_from(Sessao).where(Sessao.token_hash == token)
    )
    pelo_hash = session.scalar(
        select(func.count())
        .select_from(Sessao)
        .where(Sessao.token_hash == hash_token(token))
    )

    assert em_claro == 0
    assert pelo_hash == 1


def test_csrf_em_claro_nao_vai_para_o_banco(client, session, usuario_confirmado):
    client.post("/auth/login", json=CREDENCIAL)
    csrf = client.cookies[COOKIE_CSRF]

    sessao = session.scalars(select(Sessao)).one()

    assert sessao.csrf_hash != csrf
    assert sessao.csrf_hash == hash_token(csrf)


def test_rota_protegida_exige_sessao(client):
    assert client.get("/auth/eu").status_code == 401
    assert client.get("/contas/").status_code == 401
    assert client.get("/transacoes/").status_code == 401


def test_cookie_invalido_e_recusado(client):
    client.cookies.set(COOKIE_SESSAO, "lixo")

    assert client.get("/auth/eu").status_code == 401


def test_401_nao_anuncia_bearer(client):
    """Cookie não é esquema de autenticação HTTP (RFC 9110 §11): anunciar
    `WWW-Authenticate: Bearer` mandaria o cliente tentar o que não existe."""
    resposta = client.get("/auth/eu")

    assert "www-authenticate" not in resposta.headers


def test_logout_revoga(client, autenticado):
    assert client.post("/auth/logout", headers=autenticado).status_code == 204
    assert client.get("/auth/eu").status_code == 401


def test_logout_apaga_os_cookies(client, autenticado):
    resposta = client.post("/auth/logout", headers=autenticado)

    apagados = resposta.headers.get_list("set-cookie")
    assert any(c.startswith(COOKIE_SESSAO) for c in apagados)
    assert any(c.startswith(COOKIE_CSRF) for c in apagados)
    assert client.cookies.get(COOKIE_SESSAO) in (None, "")


def test_sessao_expirada_e_recusada(client, session, autenticado):
    sessao = session.scalars(select(Sessao)).one()
    sessao.expira_em = agora() - timedelta(seconds=1)
    session.commit()

    assert client.get("/auth/eu").status_code == 401


# --- deslize do prazo de inatividade -------------------------------------


def test_uso_desliza_o_prazo_de_inatividade(client, session, autenticado):
    """Substituiu o antigo /auth/renovar: o prazo estica sozinho com o uso."""
    sessao = session.scalars(select(Sessao)).one()
    # Encosta na metade da janela, que é o ponto em que o deslize acontece.
    sessao.expira_em = agora() + timedelta(minutes=1)
    session.commit()
    antes = sessao.expira_em

    assert client.get("/auth/eu").status_code == 200

    session.refresh(sessao)
    assert sessao.expira_em > antes


def test_deslize_nao_ultrapassa_o_teto_absoluto(client, session, autenticado):
    sessao = session.scalars(select(Sessao)).one()
    teto = agora() + timedelta(minutes=2)
    sessao.expira_em = agora() + timedelta(minutes=1)
    sessao.expira_em_absoluto = teto
    session.commit()

    assert client.get("/auth/eu").status_code == 200

    session.refresh(sessao)
    assert sessao.expira_em <= teto


def test_sessao_com_folga_nao_escreve_no_banco(client, session, autenticado):
    """Deslizar a cada requisição faria de toda leitura uma escrita."""
    sessao = session.scalars(select(Sessao)).one()
    sessao.expira_em = agora() + timedelta(minutes=SESSAO_DURACAO_MINUTOS)
    session.commit()
    antes = sessao.expira_em

    assert client.get("/auth/eu").status_code == 200

    session.refresh(sessao)
    assert sessao.expira_em == antes


def test_a_sessao_nao_sobrevive_ao_teto_absoluto(client, session, autenticado):
    sessao = session.scalars(select(Sessao)).one()
    sessao.expira_em_absoluto = agora() - timedelta(seconds=1)
    session.commit()

    assert client.get("/auth/eu").status_code == 401


# --- CSRF ----------------------------------------------------------------


def test_metodo_que_muda_estado_exige_o_token_csrf(crua, usuario_confirmado):
    """Sem o cabeçalho, só o cookie — que é o que o atacante consegue."""
    entrar(crua, usuario_confirmado.email, "senhaforte123")

    assert crua.post("/auth/logout").status_code == 403


def test_token_csrf_errado_e_recusado(client, autenticado):
    resposta = client.post(
        "/auth/logout", headers={"X-CSRF-Token": "nao-e-esse"}
    )

    assert resposta.status_code == 403
    assert resposta.json()["codigo"] == "csrf_invalido"


def test_leitura_nao_exige_token_csrf(client, autenticado):
    """GET não muda estado (RFC 9110 §9.2.1), então não precisa de prova."""
    assert client.get("/auth/eu").status_code == 200


def test_origem_estranha_e_recusada(client, autenticado, monkeypatch):
    """Camada extra sobre o token CSRF: Origin fora da lista não passa.

    `ORIGENS_PERMITIDAS` é lido no import de `deps`, então é lá que o
    monkeypatch precisa pegar.
    """
    monkeypatch.setattr(
        "src.orm.deps.ORIGENS_PERMITIDAS", ("https://app.gefi.com.br",)
    )

    resposta = client.post(
        "/auth/logout", headers={"Origin": "https://evil.example"}
    )

    assert resposta.status_code == 403
    assert resposta.json()["codigo"] == "csrf_invalido"


def test_origem_propria_passa(client, autenticado, monkeypatch):
    monkeypatch.setattr(
        "src.orm.deps.ORIGENS_PERMITIDAS", ("https://app.gefi.com.br",)
    )

    resposta = client.post(
        "/auth/logout", headers={"Origin": "https://app.gefi.com.br"}
    )

    assert resposta.status_code == 204


def test_ausencia_de_origin_nao_reprova(client, autenticado, monkeypatch):
    """Nem todo cliente envia Origin; o token CSRF já basta sozinho."""
    monkeypatch.setattr(
        "src.orm.deps.ORIGENS_PERMITIDAS", ("https://app.gefi.com.br",)
    )

    assert client.post("/auth/logout").status_code == 204


def test_csrf_de_outra_sessao_nao_serve(client, usuario_confirmado):
    """O segredo é por sessão: o da sessão A não autoriza a sessão B."""
    outro = TestClient(app)
    alheio = entrar(outro, usuario_confirmado.email, "senhaforte123")
    entrar(client, usuario_confirmado.email, "senhaforte123")

    assert client.post("/auth/logout", headers=alheio).status_code == 403


# --- sessões independentes -----------------------------------------------


def test_sessoes_de_dispositivos_diferentes_convivem(client, usuario_confirmado):
    outro = TestClient(app)
    entrar(client, usuario_confirmado.email, "senhaforte123")
    entrar(outro, usuario_confirmado.email, "senhaforte123")

    assert client.get("/auth/eu").status_code == 200
    assert outro.get("/auth/eu").status_code == 200
