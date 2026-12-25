"""Categorias: predefinidas do sistema, as da conta, e o lado do extrato."""

import pytest


@pytest.fixture(autouse=True)
def predefinidas(session):
    """As predefinições nascem no startup, que o TestClient não dispara."""
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)


@pytest.fixture
def conta(client, autenticado):
    resposta = client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    )
    assert resposta.status_code == 201
    return resposta.json()


def categorias(client, autenticado, conta):
    return client.get(
        f"/contas/{conta['id']}/categorias", headers=autenticado
    ).json()


def acha(lista, nome):
    return next(c for c in lista if c["nome"] == nome)


def lancar(client, autenticado, conta, **extra):
    corpo = {
        "descricao": "Lançamento",
        "conta_id": conta["id"],
        "data_efetivacao": "2026-09-10T10:00:00Z",
        "valor": "100.00",
        "credito": False,
        **extra,
    }
    return client.post("/transacoes/", json=corpo, headers=autenticado)


# --- a lista ---------------------------------------------------------------


def test_conta_nova_ja_tem_categorias(client, autenticado, conta):
    """A conta nasce usável, em vez de encarar uma lista vazia."""
    lista = categorias(client, autenticado, conta)

    assert len(lista) >= 15
    assert acha(lista, "Alimentação")["predefinida"] is True
    assert acha(lista, "Salário")["aplica_a"] == "credito"
    assert acha(lista, "Transferência")["aplica_a"] == "ambas"


def test_categoria_da_conta_vem_antes_da_predefinida(
    client, autenticado, conta
):
    """Quem escolheu foi alguém de lá, então acerta mais que a lista geral."""
    client.post(
        f"/contas/{conta['id']}/categorias",
        json={"nome": "Zelador"},
        headers=autenticado,
    )

    lista = categorias(client, autenticado, conta)

    assert lista[0]["nome"] == "Zelador"
    assert lista[0]["predefinida"] is False


def test_conta_nao_ve_categoria_de_outra(
    client, autenticado, conta, novo_usuario, navegador_de, por_dentro
):
    outro = novo_usuario("bruno@gefi.dev", nome="Bruno")
    dele = navegador_de(outro.email)
    sua = dele.post("/contas/", json={"nome": "Conta dele"}).json()
    dele.post(f"/contas/{sua['id']}/categorias", json={"nome": "Segredo"})

    lista = categorias(client, autenticado, conta)

    assert all(c["nome"] != "Segredo" for c in lista)


def test_nome_repetido_na_mesma_conta(client, autenticado, conta):
    corpo = {"nome": "Padaria"}
    assert (
        client.post(
            f"/contas/{conta['id']}/categorias", json=corpo, headers=autenticado
        ).status_code
        == 201
    )

    repetida = client.post(
        f"/contas/{conta['id']}/categorias", json=corpo, headers=autenticado
    )

    assert repetida.status_code == 409
    assert "já tem uma categoria" in repetida.json()["detail"]


# --- predefinidas são de ninguém -------------------------------------------


def test_predefinida_nao_e_alterada(client, autenticado, conta):
    """Mudariam em silêncio para todas as outras contas do sistema."""
    alimentacao = acha(categorias(client, autenticado, conta), "Alimentação")

    resposta = client.put(
        f"/categorias/{alimentacao['id']}",
        json={"nome": "Rango"},
        headers=autenticado,
    )

    assert resposta.status_code == 403


def test_predefinida_nao_e_removida(client, autenticado, conta):
    alimentacao = acha(categorias(client, autenticado, conta), "Alimentação")

    assert (
        client.delete(
            f"/categorias/{alimentacao['id']}", headers=autenticado
        ).status_code
        == 403
    )


# --- o lado do extrato -----------------------------------------------------


def test_categoria_de_entrada_nao_serve_a_saida(client, autenticado, conta):
    """Sem isto, "Salário" apareceria somando no relatório de despesas."""
    salario = acha(categorias(client, autenticado, conta), "Salário")

    resposta = lancar(
        client, autenticado, conta, credito=False, categoria_id=salario["id"]
    )

    assert resposta.status_code == 409
    assert "não se aplica a saídas" in resposta.json()["detail"]


def test_categoria_de_saida_nao_serve_a_entrada(client, autenticado, conta):
    mercado = acha(categorias(client, autenticado, conta), "Alimentação")

    resposta = lancar(
        client, autenticado, conta, credito=True, categoria_id=mercado["id"]
    )

    assert resposta.status_code == 409
    assert "não se aplica a entradas" in resposta.json()["detail"]


def test_categoria_ambas_serve_aos_dois_lados(client, autenticado, conta):
    transferencia = acha(
        categorias(client, autenticado, conta), "Transferência"
    )

    for credito in (True, False):
        resposta = lancar(
            client,
            autenticado,
            conta,
            credito=credito,
            categoria_id=transferencia["id"],
        )
        assert resposta.status_code == 201


def test_virar_o_lancamento_revalida_a_categoria(client, autenticado, conta):
    """A armadilha: a transação nasce válida e a edição a invalida.

    Um lançamento classificado como "Alimentação" que vira entrada
    passaria a somar como receita de alimentação. A conferência tem de
    olhar o estado FINAL, não o pedido.
    """
    alimentacao = acha(categorias(client, autenticado, conta), "Alimentação")
    criada = lancar(
        client, autenticado, conta, credito=False, categoria_id=alimentacao["id"]
    ).json()

    virada = client.put(
        f"/transacoes/{criada['id']}",
        json={"credito": True},
        headers=autenticado,
    )

    assert virada.status_code == 409
    # E o lançamento continua como estava, não meio alterado.
    depois = client.get(
        f"/transacoes/{criada['id']}", headers=autenticado
    ).json()
    assert depois["credito"] is False
    assert depois["categoria_nome"] == "Alimentação"


def test_categoria_de_outra_conta_da_404(
    client, autenticado, conta, novo_usuario, navegador_de
):
    """404 e não 403: nem se confirma que aquela categoria existe."""
    outro = novo_usuario("bruno@gefi.dev", nome="Bruno")
    dele = navegador_de(outro.email)
    sua = dele.post("/contas/", json={"nome": "Conta dele"}).json()
    alheia = dele.post(
        f"/contas/{sua['id']}/categorias", json={"nome": "Alheia"}
    ).json()

    resposta = lancar(client, autenticado, conta, categoria_id=alheia["id"])

    assert resposta.status_code == 404


# --- a transação carrega o nome --------------------------------------------


def test_lancamento_traz_o_nome_da_categoria(client, autenticado, conta):
    alimentacao = acha(categorias(client, autenticado, conta), "Alimentação")

    criada = lancar(
        client, autenticado, conta, categoria_id=alimentacao["id"]
    ).json()

    assert criada["categoria_nome"] == "Alimentação"
    lista = client.get("/transacoes/", headers=autenticado).json()
    assert lista[0]["categoria_nome"] == "Alimentação"


def test_lancamento_sem_categoria_e_valido(client, autenticado, conta):
    """Extrato importado chega sem categoria; classificar depois é normal."""
    criada = lancar(client, autenticado, conta).json()

    assert criada["categoria_id"] is None
    assert criada["categoria_nome"] is None


def test_classificar_depois(client, autenticado, conta):
    alimentacao = acha(categorias(client, autenticado, conta), "Alimentação")
    criada = lancar(client, autenticado, conta).json()

    atualizada = client.put(
        f"/transacoes/{criada['id']}",
        json={"categoria_id": alimentacao["id"]},
        headers=autenticado,
    ).json()

    assert atualizada["categoria_nome"] == "Alimentação"


# --- remoção ---------------------------------------------------------------


def test_categoria_em_uso_nao_e_removida(client, autenticado, conta):
    """Apagar em cascata mudaria o relatório de meses fechados."""
    propria = client.post(
        f"/contas/{conta['id']}/categorias",
        json={"nome": "Padaria"},
        headers=autenticado,
    ).json()
    lancar(client, autenticado, conta, categoria_id=propria["id"])

    resposta = client.delete(
        f"/categorias/{propria['id']}", headers=autenticado
    )

    assert resposta.status_code == 409
    assert "Reclassifique" in resposta.json()["detail"]


def test_categoria_sem_uso_e_removida(client, autenticado, conta):
    propria = client.post(
        f"/contas/{conta['id']}/categorias",
        json={"nome": "Padaria"},
        headers=autenticado,
    ).json()

    assert (
        client.delete(
            f"/categorias/{propria['id']}", headers=autenticado
        ).status_code
        == 204
    )
    assert all(
        c["nome"] != "Padaria" for c in categorias(client, autenticado, conta)
    )


def test_membro_comum_cria_mas_nao_renomeia(
    client, autenticado, conta, novo_usuario, navegador_de, por_dentro
):
    """A assimetria de propósito.

    Classificar é do dia a dia; renomear muda o significado do histórico
    de todo mundo.
    """
    outro = novo_usuario("bruno@gefi.dev", nome="Bruno")
    por_dentro(conta["id"], outro.id)
    dele = navegador_de(outro.email)

    criada = dele.post(
        f"/contas/{conta['id']}/categorias", json={"nome": "Padaria"}
    )
    assert criada.status_code == 201

    renomear = dele.put(
        f"/categorias/{criada.json()['id']}", json={"nome": "Outro nome"}
    )
    assert renomear.status_code == 403
