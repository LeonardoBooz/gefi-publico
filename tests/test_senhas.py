"""Troca de senha por quem já está autenticado."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.config import COOKIE_CSRF, COOKIE_SESSAO
from src.main import app
from src.orm.models import Sessao, Usuario

from tests.conftest import entrar

CREDENCIAL = {"email": "ana@gefi.dev", "senha": "senhaforte123"}
NOVA = "outrasenha4567"


def alterar(client, cabecalho, atual=CREDENCIAL["senha"], nova=NOVA):
    return client.post(
        "/auth/senha/alterar",
        json={"senha_atual": atual, "nova_senha": nova},
        headers=cabecalho,
    )


def test_troca_exige_a_senha_atual(client, autenticado):
    """O ponto da mudança: sessão sozinha não basta para trocar a senha."""
    resposta = alterar(client, autenticado, atual="chuteErrado123")

    assert resposta.status_code == 403
    assert resposta.json()["codigo"] == "senha_atual_incorreta"


def test_errar_a_senha_atual_nao_derruba_a_sessao(client, autenticado):
    """403 e não 401, e é por isto.

    401 é o que o cliente lê como "a sessão acabou" — interceptador que
    manda para o login em qualquer 401 é dos padrões mais comuns de
    frontend. Aqui a sessão está válida: quem falhou foi a prova extra.
    Responder 401 deslogaria quem só errou de tecla.
    """
    alterar(client, autenticado, atual="chuteErrado123")

    assert client.get("/auth/eu", headers=autenticado).status_code == 200


def test_senha_nao_muda_quando_a_atual_esta_errada(
    client, session, autenticado, usuario_confirmado
):
    alterar(client, autenticado, atual="chuteErrado123")

    assert client.post("/auth/login", json=CREDENCIAL).status_code == 200


def test_troca_com_a_senha_atual_correta(client, autenticado, usuario_confirmado):
    assert alterar(client, autenticado).status_code == 204

    assert client.post("/auth/login", json=CREDENCIAL).status_code == 401
    assert (
        client.post(
            "/auth/login", json={"email": CREDENCIAL["email"], "senha": NOVA}
        ).status_code
        == 200
    )


def test_put_de_usuario_nao_troca_mais_a_senha(
    client, autenticado, usuario_confirmado
):
    """O campo saiu do schema: o PUT genérico não é caminho de senha."""
    resposta = client.put(
        f"/usuarios/{usuario_confirmado.id}",
        json={"senha": "coladaPorAli123"},
        headers=autenticado,
    )

    assert resposta.status_code in (200, 422)
    assert client.post("/auth/login", json=CREDENCIAL).status_code == 200


def test_nova_igual_a_atual_e_recusada(client, autenticado):
    resposta = alterar(client, autenticado, nova=CREDENCIAL["senha"])

    assert resposta.status_code == 409


def test_troca_derruba_os_outros_dispositivos(client, usuario_confirmado):
    outro = TestClient(app)
    entrar(outro, CREDENCIAL["email"], CREDENCIAL["senha"])
    cabecalho = entrar(client, CREDENCIAL["email"], CREDENCIAL["senha"])

    assert alterar(client, cabecalho).status_code == 204

    assert outro.get("/auth/eu").status_code == 401


def test_quem_troca_continua_logado_com_sessao_nova(
    client, session, usuario_confirmado
):
    """Mudança de privilégio rotaciona o identificador, sem deslogar."""
    cabecalho = entrar(client, CREDENCIAL["email"], CREDENCIAL["senha"])
    antes = client.cookies[COOKIE_SESSAO]

    assert alterar(client, cabecalho).status_code == 204

    assert client.cookies[COOKIE_SESSAO] != antes
    assert client.get("/auth/eu").status_code == 200

    # A sessão antiga ficou revogada no banco, não apenas esquecida.
    vivas = session.scalars(
        select(Sessao).where(Sessao.revogada_em.is_(None))
    ).all()
    assert len(vivas) == 1


def test_troca_rotaciona_tambem_o_segredo_csrf(client, usuario_confirmado):
    cabecalho = entrar(client, CREDENCIAL["email"], CREDENCIAL["senha"])
    antes = client.cookies[COOKIE_CSRF]

    alterar(client, cabecalho)

    assert client.cookies[COOKIE_CSRF] != antes


def test_troca_exige_token_csrf(crua, usuario_confirmado):
    entrar(crua, usuario_confirmado.email)

    resposta = crua.post(
        "/auth/senha/alterar",
        json={"senha_atual": CREDENCIAL["senha"], "nova_senha": NOVA},
    )

    assert resposta.status_code == 403


def test_conta_so_google_nao_troca_senha_por_aqui(client, session):
    """Sem senha local não há o que reautenticar; definir a primeira pela
    sessão daria acesso que sobrevive à revogação dela."""
    usuario = Usuario(
        nome="Google",
        ultimo_nome="Unico",
        email="google@gefi.dev",
        apelido="google.unico",
        senha=None,
        email_verificado=True,
    )
    session.add(usuario)
    session.commit()

    from src.orm.engine import SessionLocal
    from src.service.sessoes import ServiceSessoes

    outra = SessionLocal()
    emitida, _ = ServiceSessoes(outra)._liberar(
        outra.scalars(
            select(Usuario).where(Usuario.email == "google@gefi.dev")
        ).one()
    )
    outra.close()

    client.cookies.set(COOKIE_SESSAO, emitida.token)
    resposta = client.post(
        "/auth/senha/alterar",
        json={"senha_atual": "qualquer", "nova_senha": NOVA},
        headers={"X-CSRF-Token": emitida.csrf},
    )

    assert resposta.status_code == 409
