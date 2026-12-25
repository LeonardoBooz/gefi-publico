"""Comentários, reações e menções nos itens de um caixa."""

import pytest

from tests.test_categorizar import lancar


@pytest.fixture
def casa(client, autenticado):
    return client.post("/contas/", json={"nome": "Casa"}).json()


@pytest.fixture
def bia(novo_usuario, por_dentro, casa):
    pessoa = novo_usuario("bia@gefi.dev", nome="Bia", apelido="bia")
    por_dentro(casa["id"], pessoa.id)
    return pessoa


@pytest.fixture
def mercado(client, casa):
    return lancar(client, casa, "Mercado da festa", "300.00", data="2026-12-05T12:00:00Z")


def avisos(cliente):
    return cliente.get("/notificacoes/").json()["itens"]


def test_comentar_mencionar_e_avisar(client, casa, bia, mercado, navegador_de):
    url = f"/transacoes/{mercado['id']}/comentarios"

    resposta = client.post(url, json={"texto": "  @bia manda o comprovante? @ninguem @bia  "})

    assert resposta.status_code == 201, resposta.text
    comentario = resposta.json()
    assert comentario["texto"] == "@bia manda o comprovante? @ninguem @bia"
    assert comentario["mencoes"] == ["bia"], "só membro do caixa vale como menção"
    assert comentario["meu"] and comentario["pode_apagar"]
    dela = navegador_de("bia@gefi.dev")
    aviso = avisos(dela)[0]
    assert aviso["tipo"] == "mencao" and "Ana mencionou você" in aviso["titulo"]
    assert "Mercado da festa" in aviso["titulo"] and aviso["link"] == "/transacoes"
    assert len(avisos(dela)) == 1, "duas menções no mesmo texto avisam uma vez"

    # A Bia responde: a Ana, que lançou, é avisada da conversa.
    dela.post(url, json={"texto": "Mando sim!"})
    assert avisos(client)[0]["tipo"] == "comentario"

    discussao = client.get(url).json()
    assert [c["texto"] for c in discussao["comentarios"]] == [comentario["texto"], "Mando sim!"]
    # A Ana administra o caixa: não edita o da Bia, mas pode apagá-lo.
    assert not discussao["comentarios"][1]["meu"] and discussao["comentarios"][1]["pode_apagar"]
    assert [p["apelido"] for p in discussao["mencionaveis"]] == ["bia"]
    # A lista de lançamentos conta a conversa.
    lista = client.get("/transacoes/", params={"conta_id": casa["id"]}).json()
    itens = lista["itens"] if isinstance(lista, dict) else lista
    assert next(t for t in itens if t["id"] == mercado["id"])["comentarios"] == 2


def test_reagir_alterna(client, casa, bia, mercado, navegador_de):
    url = f"/transacoes/{mercado['id']}/reacoes"
    dela = navegador_de("bia@gefi.dev")

    client.post(url, json={"emoji": "🎉"})
    reacoes = dela.post(url, json={"emoji": "🎉"}).json()
    assert reacoes == [{"emoji": "🎉", "total": 2, "minha": True, "quem": ["Ana", "Bia"]}]

    reacoes = dela.post(url, json={"emoji": "🎉"}).json()
    assert reacoes[0]["total"] == 1 and reacoes[0]["minha"] is False
    assert client.post(url, json={"emoji": "💩"}).status_code == 422

    comentario = client.post(f"/transacoes/{mercado['id']}/comentarios", json={"texto": "Festa!"}).json()
    no_comentario = dela.post(f"/comentarios/{comentario['id']}/reacoes", json={"emoji": "❤️"}).json()
    assert no_comentario[0]["emoji"] == "❤️"
    discussao = client.get(f"/transacoes/{mercado['id']}/comentarios").json()
    assert discussao["reacoes"][0]["emoji"] == "🎉"
    assert discussao["comentarios"][0]["reacoes"][0]["quem"] == ["Bia"]


def test_editar_e_apagar(client, casa, bia, mercado, navegador_de):
    dela = navegador_de("bia@gefi.dev")
    da_bia = dela.post(f"/transacoes/{mercado['id']}/comentarios", json={"texto": "primeiro"}).json()

    # Só a autora edita; a Ana (administradora) não edita, mas apaga.
    assert client.put(f"/comentarios/{da_bia['id']}", json={"texto": "outro"}).status_code == 403
    editado = dela.put(f"/comentarios/{da_bia['id']}", json={"texto": "corrigido"}).json()
    assert editado["texto"] == "corrigido" and editado["editado_em"] is not None

    da_ana = client.post(f"/transacoes/{mercado['id']}/comentarios", json={"texto": "meu"}).json()
    assert dela.delete(f"/comentarios/{da_ana['id']}").status_code == 403
    assert client.delete(f"/comentarios/{da_bia['id']}").status_code == 204
    assert [c["id"] for c in client.get(f"/transacoes/{mercado['id']}/comentarios").json()["comentarios"]] == [da_ana["id"]]


def test_decisao_e_projeto_tambem_conversam(client, casa, bia, navegador_de):
    projeto = client.post(f"/contas/{casa['id']}/projetos", json={"nome": "Geladeira"}).json()
    dela = navegador_de("bia@gefi.dev")

    dela.post(f"/projetos/{projeto['id']}/comentarios", json={"texto": "A de inox?"})

    assert avisos(client)[0]["tipo"] == "comentario" and avisos(client)[0]["link"] == "/projetos"
    assert client.get(f"/projetos/{projeto['id']}/comentarios").json()["comentarios"][0]["texto"] == "A de inox?"


def test_estranho_nao_le_nem_comenta(client, casa, mercado, novo_usuario, navegador_de):
    novo_usuario("fora@gefi.dev")
    fora = navegador_de("fora@gefi.dev")
    comentario = client.post(f"/transacoes/{mercado['id']}/comentarios", json={"texto": "segredo"}).json()

    assert fora.get(f"/transacoes/{mercado['id']}/comentarios").status_code == 404
    assert fora.post(f"/transacoes/{mercado['id']}/comentarios", json={"texto": "oi"}).status_code == 404
    assert fora.post(f"/comentarios/{comentario['id']}/reacoes", json={"emoji": "👍"}).status_code == 404
    assert fora.delete(f"/comentarios/{comentario['id']}").status_code == 404


def test_apagar_o_lancamento_leva_a_conversa(client, casa, mercado):
    client.post(f"/transacoes/{mercado['id']}/comentarios", json={"texto": "vai sumir"})
    client.post(f"/transacoes/{mercado['id']}/reacoes", json={"emoji": "👍"})

    assert client.delete(f"/transacoes/{mercado['id']}").status_code == 204


def test_comentario_vazio_e_recusado(client, casa, mercado):
    assert client.post(f"/transacoes/{mercado['id']}/comentarios", json={"texto": "   "}).status_code == 422
