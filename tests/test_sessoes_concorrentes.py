"""Gestão dos dispositivos com sessão aberta."""

import pytest
from sqlalchemy import func, select

from src.config import MAX_SESSOES_POR_USUARIO
from src.orm.models import Sessao

from tests.conftest import SENHA, entrar

EMAIL = "ana@gefi.dev"


def test_lista_traz_as_sessoes_vivas(client, autenticado, navegador_de):
    navegador_de(EMAIL)
    navegador_de(EMAIL)

    sessoes = client.get("/auth/sessoes").json()

    assert len(sessoes) == 3


def test_lista_marca_qual_e_a_atual(client, autenticado, navegador_de):
    navegador_de(EMAIL)

    sessoes = client.get("/auth/sessoes").json()

    assert sum(s["atual"] for s in sessoes) == 1


def test_lista_guarda_a_origem_para_o_dono_reconhecer(client, usuario_confirmado):
    client.post(
        "/auth/login",
        json={"email": EMAIL, "senha": SENHA},
        headers={"User-Agent": "Firefox/141.0"},
    )

    atual = next(s for s in client.get("/auth/sessoes").json() if s["atual"])

    assert atual["user_agent"] == "Firefox/141.0"
    assert atual["ip"]


def test_user_agent_gigante_nao_derruba_o_login(client, usuario_confirmado):
    """O cabeçalho vem do cliente e pode ter qualquer tamanho."""
    resposta = client.post(
        "/auth/login",
        json={"email": EMAIL, "senha": SENHA},
        headers={"User-Agent": "N" * 5000},
    )

    assert resposta.status_code == 200
    atual = next(s for s in client.get("/auth/sessoes").json() if s["atual"])
    assert len(atual["user_agent"]) == 255


def test_lista_nao_expoe_sessao_de_outro_usuario(
    client, autenticado, novo_usuario, navegador_de
):
    outro = novo_usuario("bruno@gefi.dev", nome="Bruno")
    navegador_de(outro.email)

    sessoes = client.get("/auth/sessoes").json()

    assert len(sessoes) == 1


def test_lista_omite_sessao_revogada(client, autenticado, navegador_de):
    outro = navegador_de(EMAIL)
    outro.post("/auth/logout")

    assert len(client.get("/auth/sessoes").json()) == 1


# --- encerrar uma --------------------------------------------------------


def test_derruba_um_dispositivo_especifico(client, autenticado, navegador_de):
    outro = navegador_de(EMAIL)
    alvo = next(s for s in client.get("/auth/sessoes").json() if not s["atual"])

    assert client.delete(f"/auth/sessoes/{alvo['id']}").status_code == 204

    assert outro.get("/auth/eu").status_code == 401
    assert client.get("/auth/eu").status_code == 200


def test_derrubar_a_propria_sessao_equivale_a_logout(client, autenticado):
    minha = client.get("/auth/sessoes").json()[0]

    assert client.delete(f"/auth/sessoes/{minha['id']}").status_code == 204

    assert client.get("/auth/eu").status_code == 401


def test_nao_da_para_derrubar_sessao_alheia(
    client, autenticado, novo_usuario, navegador_de
):
    """404 e não 403: confirmar o id já contaria algo da conta alheia."""
    alheia = navegador_de(novo_usuario("bruno@gefi.dev", nome="Bruno").email)
    id_alheio = alheia.get("/auth/sessoes").json()[0]["id"]

    assert client.delete(f"/auth/sessoes/{id_alheio}").status_code == 404
    assert alheia.get("/auth/eu").status_code == 200


def test_derrubar_sessao_inexistente_da_404(client, autenticado):
    inexistente = "00000000-0000-0000-0000-000000000000"

    assert client.delete(f"/auth/sessoes/{inexistente}").status_code == 404


def test_derrubar_exige_token_csrf(crua, usuario_confirmado):
    entrar(crua, EMAIL)
    minha = crua.get("/auth/sessoes").json()[0]

    assert crua.delete(f"/auth/sessoes/{minha['id']}").status_code == 403


# --- encerrar as outras --------------------------------------------------


def test_encerrar_outras_mantem_a_atual(client, autenticado, navegador_de):
    primeiro = navegador_de(EMAIL)
    segundo = navegador_de(EMAIL)

    resposta = client.post("/auth/sessoes/encerrar-outras")

    assert resposta.json() == {"encerradas": 2}
    assert client.get("/auth/eu").status_code == 200
    assert primeiro.get("/auth/eu").status_code == 401
    assert segundo.get("/auth/eu").status_code == 401


def test_encerrar_outras_sem_outras_nao_faz_nada(client, autenticado):
    assert client.post("/auth/sessoes/encerrar-outras").json() == {
        "encerradas": 0
    }


def test_encerrar_outras_nao_toca_em_outro_usuario(
    client, autenticado, novo_usuario, navegador_de
):
    alheia = navegador_de(novo_usuario("bruno@gefi.dev", nome="Bruno").email)

    client.post("/auth/sessoes/encerrar-outras")

    assert alheia.get("/auth/eu").status_code == 200


# --- teto de sessões simultâneas -----------------------------------------


def test_teto_revoga_a_mais_antiga(client, session, usuario_confirmado):
    """Passar do teto não recusa o login: derruba a sessão mais velha."""
    for _ in range(MAX_SESSOES_POR_USUARIO + 3):
        entrar(client, EMAIL)

    vivas = session.scalar(
        select(func.count())
        .select_from(Sessao)
        .where(Sessao.revogada_em.is_(None))
    )
    assert vivas == MAX_SESSOES_POR_USUARIO


def test_teto_derruba_a_sessao_mais_velha_de_verdade(
    client, usuario_confirmado, navegador_de, monkeypatch
):
    monkeypatch.setattr("src.service.sessoes.MAX_SESSOES_POR_USUARIO", 2)
    mais_velho = navegador_de(EMAIL)
    novo = navegador_de(EMAIL)

    navegador_de(EMAIL)  # estoura o teto

    assert mais_velho.get("/auth/eu").status_code == 401
    assert novo.get("/auth/eu").status_code == 200


@pytest.mark.parametrize("quantidade", [1, 3])
def test_abaixo_do_teto_convivem(
    client, usuario_confirmado, navegador_de, quantidade
):
    abertos = [navegador_de(EMAIL) for _ in range(quantidade)]

    assert all(n.get("/auth/eu").status_code == 200 for n in abertos)
