"""O modo Categorizar: sugestão, progresso e conquistas."""

from datetime import date, datetime, timezone

import pytest

from src.categorizacao import conquistas
from src.categorizacao.sugestao import normalizar, por_palavra


def lancar(client, conta, descricao, valor="50.00", credito=False, data="2026-12-05T10:00:00Z", **extra):
    resposta = client.post(
        "/transacoes/",
        json={"descricao": descricao, "conta_id": conta["id"], "data_efetivacao": data,
              "valor": valor, "credito": credito, **extra},
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


@pytest.fixture(autouse=True)
def predefinidas(session):
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)


@pytest.fixture
def conta(client, autenticado):
    return client.post("/contas/", json={"nome": "Casa"}).json()


def categorias(client, conta):
    return {c["nome"]: c for c in client.get(f"/contas/{conta['id']}/categorias").json()}


# --- sugestão ------------------------------------------------------------------


@pytest.mark.parametrize(
    "descricao,esperada",
    [
        ("CARTAO DEBITO - AUTO POSTO BELA JOIA", "Combustível"),
        ("DEBITO PIX - TELEFONICA BRASIL S.A.", "Internet e telefone"),
        ("UBER *TRIP 8812", "App de transporte"),
        ("IFOOD *LANCHES", "Delivery"),
        ("Supermercado Bom Preço", "Mercado"),
        ("DEBITO PIX - Fulano de Tal", None),
    ],
)
def test_palavra_chave(descricao, esperada):
    assert por_palavra(descricao) == esperada


def test_normalizar_tira_prefixo_de_banco_numeros_e_acento():
    assert normalizar("CARTÃO DÉBITO - Padaria São João 123") == "padaria sao joao"


def test_historico_da_conta_vence_a_palavra_chave(client, conta):
    nomes = categorias(client, conta)
    # A casa decidiu que o posto da esquina é "Mercado" (vende pão também).
    lancar(client, conta, "AUTO POSTO ESQUINA 01", categoria_id=nomes["Mercado"]["id"])
    lancar(client, conta, "AUTO POSTO ESQUINA 02", categoria_id=nomes["Mercado"]["id"])
    alvo = lancar(client, conta, "AUTO POSTO ESQUINA 03")
    outro = lancar(client, conta, "POSTO SHELL CENTRO")

    pendentes = {p["transacao_id"]: p for p in client.get(f"/contas/{conta['id']}/categorizar").json()["pendentes"]}

    assert pendentes[alvo["id"]]["sugestao_id"] == nomes["Mercado"]["id"]
    assert pendentes[alvo["id"]]["sugestao_motivo"] == "historico"
    assert pendentes[outro["id"]]["sugestao_id"] == nomes["Combustível"]["id"]
    assert pendentes[outro["id"]]["sugestao_motivo"] == "palavra"


def test_sugestao_respeita_o_lado(client, conta):
    nomes = categorias(client, conta)
    lancar(client, conta, "ESTORNO LOJA", categoria_id=nomes["Compras"]["id"])
    # Mesma descrição, agora numa ENTRADA: "Compras" (saída) não serve.
    entrada = lancar(client, conta, "ESTORNO LOJA", credito=True)

    [pendente] = client.get(f"/contas/{conta['id']}/categorizar").json()["pendentes"]

    assert pendente["transacao_id"] == entrada["id"]
    assert pendente["sugestao_id"] == nomes["Reembolso"]["id"]


# --- aplicar e progresso -------------------------------------------------------


def test_categorizar_marca_quem_e_conta_no_progresso(client, conta, session, usuario_confirmado):
    from src.orm.models import Transacao

    nomes = categorias(client, conta)
    a = lancar(client, conta, "Mercado do bairro")
    lancar(client, conta, "Outro gasto")

    resposta = client.post(
        f"/contas/{conta['id']}/categorizar/{a['id']}", json={"categoria_id": nomes["Mercado"]["id"]}
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["progresso"]["pendentes"] == 1
    assert [c["id"] for c in corpo["conquistas_novas"]] == ["primeira"]
    linha = session.get(Transacao, a["id"])
    session.refresh(linha)
    assert linha.categorizada_por == usuario_confirmado.id and linha.categorizada_em is not None
    # A segunda não repete a conquista.
    b = client.get(f"/contas/{conta['id']}/categorizar").json()["pendentes"][0]
    segunda = client.post(
        f"/contas/{conta['id']}/categorizar/{b['transacao_id']}",
        json={"categoria_id": nomes["Outras despesas"]["id"]},
    ).json()
    assert segunda["conquistas_novas"] == []
    assert segunda["progresso"]["pendentes"] == 0


def test_categoria_do_lado_errado_e_recusada(client, conta):
    nomes = categorias(client, conta)
    gasto = lancar(client, conta, "Mercado")

    resposta = client.post(
        f"/contas/{conta['id']}/categorizar/{gasto['id']}", json={"categoria_id": nomes["Salário"]["id"]}
    )

    assert resposta.status_code in (409, 422)


def test_transacao_de_outra_conta_e_404(client, conta):
    outra = client.post("/contas/", json={"nome": "Outra"}).json()
    gasto = lancar(client, outra, "Mercado")
    nomes = categorias(client, conta)

    resposta = client.post(
        f"/contas/{conta['id']}/categorizar/{gasto['id']}", json={"categoria_id": nomes["Mercado"]["id"]}
    )

    assert resposta.status_code == 404


def test_tirar_a_categoria_tira_o_credito(client, conta, session):
    from src.orm.models import Transacao

    nomes = categorias(client, conta)
    gasto = lancar(client, conta, "Mercado", categoria_id=nomes["Mercado"]["id"])
    client.put(f"/transacoes/{gasto['id']}", json={"categoria_id": None})

    linha = session.get(Transacao, gasto["id"])
    session.refresh(linha)
    assert linha.categorizada_por is None


def test_mes_impecavel(client, conta):
    nomes = categorias(client, conta)
    for i in range(conquistas.MINIMO_DO_MES):
        lancar(client, conta, f"Mercado {i}", categoria_id=nomes["Mercado"]["id"])

    resumo = client.get("/categorizar/conquistas").json()

    feitas = {c["id"] for c in resumo["conquistas"] if c["conquistada"]}
    assert {"primeira", "mes_impecavel"} <= feitas
    assert resumo["total"] == conquistas.MINIMO_DO_MES


def test_icone_na_categoria_propria(client, conta):
    criada = client.post(f"/contas/{conta['id']}/categorias", json={"nome": "Feira", "icone": "carrinho"})
    assert criada.status_code == 201 and criada.json()["icone"] == "carrinho"
    assert client.post(f"/contas/{conta['id']}/categorias", json={"nome": "X1", "icone": "foguete"}).status_code == 422
    assert categorias(client, conta)["Combustível"]["icone"] == "bomba"


# --- conquistas (puras) --------------------------------------------------------


def test_semanas_seguidas():
    hoje = date(2026, 12, 10)  # quinta
    dias = [datetime(2026, 12, d, tzinfo=timezone.utc) for d in (9, 2)] + [
        datetime(2026, 11, d, tzinfo=timezone.utc) for d in (25, 18, 4)
    ]
    assert conquistas.semanas_seguidas(dias, hoje) == 4
    # Sem nada nesta semana, conta a partir da anterior.
    assert conquistas.semanas_seguidas(dias[1:], hoje) == 3
