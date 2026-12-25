"""Transações e o saldo derivado delas."""

import pytest

from src.security import hash_senha


@pytest.fixture
def conta(client, autenticado):
    return client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()


def lancamento(conta_id, valor, credito=True, descricao="Lancamento"):
    return {
        "descricao": descricao,
        "conta_id": conta_id,
        "data_efetivacao": "2026-09-01T10:00:00Z",
        "data_retorno": "2026-09-02T10:00:00Z",
        "valor": valor,
        "credito": credito,
    }


def test_criar_transacao(client, autenticado, conta):
    resposta = client.post(
        "/transacoes/", json=lancamento(conta["id"], "1500.00"), headers=autenticado
    )

    assert resposta.status_code == 201
    assert resposta.json()["credito"] is True


def test_usuario_vem_do_token(client, autenticado, conta, usuario_confirmado):
    resposta = client.post(
        "/transacoes/", json=lancamento(conta["id"], "10.00"), headers=autenticado
    )

    assert resposta.json()["usuario_id"] == str(usuario_confirmado.id)


def test_saldo_soma_credito_e_subtrai_debito(client, autenticado, conta):
    client.post(
        "/transacoes/", json=lancamento(conta["id"], "1500.00", True), headers=autenticado
    )
    client.post(
        "/transacoes/", json=lancamento(conta["id"], "400.00", False), headers=autenticado
    )

    saldo = client.get(f"/contas/{conta['id']}", headers=autenticado).json()["saldo"]

    assert float(saldo) == 1100.0


def test_valor_negativo_e_recusado(client, autenticado, conta):
    resposta = client.post(
        "/transacoes/", json=lancamento(conta["id"], "-10.00"), headers=autenticado
    )

    assert resposta.status_code == 422


def test_data_de_retorno_anterior_a_efetivacao_e_recusada(client, autenticado, conta):
    corpo = lancamento(conta["id"], "10.00")
    corpo["data_retorno"] = "2026-08-01T10:00:00Z"

    assert client.post("/transacoes/", json=corpo, headers=autenticado).status_code == 422


def test_nao_da_para_lancar_em_conta_alheia(conta, novo_usuario, navegador_de):
    intruso = navegador_de(novo_usuario("bruno@gefi.dev", nome="Bruno").email)

    resposta = intruso.post(
        "/transacoes/", json=lancamento(conta["id"], "10.00")
    )

    assert resposta.status_code == 404
    assert intruso.get("/transacoes/").json() == []


def test_atualizar_e_remover(client, autenticado, conta):
    criada = client.post(
        "/transacoes/", json=lancamento(conta["id"], "50.00"), headers=autenticado
    ).json()

    alterada = client.put(
        f"/transacoes/{criada['id']}",
        json={"descricao": "Ajustada", "valor": "75.00"},
        headers=autenticado,
    )
    assert alterada.status_code == 200
    assert alterada.json()["descricao"] == "Ajustada"
    assert float(alterada.json()["valor"]) == 75.0

    assert (
        client.delete(f"/transacoes/{criada['id']}", headers=autenticado).status_code
        == 204
    )
    assert (
        client.get(f"/transacoes/{criada['id']}", headers=autenticado).status_code == 404
    )


def test_filtrar_por_conta(client, autenticado, conta):
    outra = client.post(
        "/contas/", json={"nome": "Conta Viagem"}, headers=autenticado
    ).json()
    client.post(
        "/transacoes/", json=lancamento(conta["id"], "10.00"), headers=autenticado
    )
    client.post(
        "/transacoes/", json=lancamento(outra["id"], "20.00"), headers=autenticado
    )

    todas = client.get("/transacoes/", headers=autenticado).json()
    filtradas = client.get(
        f"/transacoes/?conta_id={conta['id']}", headers=autenticado
    ).json()

    assert len(todas) == 2
    assert len(filtradas) == 1


def test_atualizar_transacao_sem_data_retorno(client, autenticado, conta):
    """`data_retorno` é opcional, então a validação da ordem das datas
    precisa tolerar o nulo — senão editar essas transações dá 500."""
    corpo = lancamento(conta["id"], "100.00")
    del corpo["data_retorno"]
    criada = client.post("/transacoes/", json=corpo, headers=autenticado).json()

    resposta = client.put(
        f"/transacoes/{criada['id']}",
        json={"descricao": "Renomeada"},
        headers=autenticado,
    )

    assert resposta.status_code == 200
    assert resposta.json()["descricao"] == "Renomeada"


# --- ordem e paginação ----------------------------------------------------


def lancar(client, autenticado, conta_id, descricao, dia):
    return client.post(
        "/transacoes/",
        json={
            "descricao": descricao,
            "conta_id": conta_id,
            "data_efetivacao": f"2026-09-{dia:02d}T10:00:00Z",
            "valor": "10.00",
            "credito": True,
        },
        headers=autenticado,
    )


def test_lista_vem_do_mais_recente_para_o_mais_antigo(
    client, autenticado, conta
):
    """A ordem de um extrato.

    Era crescente, e por isso o cartão "Últimos lançamentos" — que pede
    `limite=8` — mostrava os oito MAIS ANTIGOS da conta.
    """
    for dia, nome in [(1, "primeiro"), (10, "meio"), (20, "ultimo")]:
        lancar(client, autenticado, conta["id"], nome, dia)

    lista = client.get("/transacoes/", headers=autenticado).json()

    assert [t["descricao"] for t in lista] == ["ultimo", "meio", "primeiro"]


def test_limite_pega_os_mais_recentes(client, autenticado, conta):
    for dia, nome in [(1, "antigo"), (10, "meio"), (20, "novo")]:
        lancar(client, autenticado, conta["id"], nome, dia)

    lista = client.get("/transacoes/?limite=2", headers=autenticado).json()

    assert [t["descricao"] for t in lista] == ["novo", "meio"]


def test_empate_total_e_desfeito_pelo_id(client, autenticado, conta, session):
    """Ordem TOTAL, mesmo quando as datas não distinguem nada.

    Importar um extrato cria várias transações com a mesma data de
    efetivação e o mesmo instante de criação. Aí só o `id` desempata — e
    sem um desempate o banco pode devolver ordem diferente a cada consulta,
    o que faz a paginação por deslocamento repetir linha numa página e
    perder em outra.

    Escrito direto no banco de propósito: pela API, `data_criacao` sai de
    `agora()` e nunca empata, então o teste não tocaria neste caminho —
    passaria igual com ou sem o desempate.
    """
    from datetime import datetime, timezone
    from uuid import uuid4

    from src.orm.models import Transacao, TransacaoFinanceira, TransaoConta

    instante = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)
    ids = []
    for i in range(8):
        transacao = Transacao(
            id=uuid4(),
            descricao=f"lote-{i:02d}",
            usuario_id=conta["criador"],
            data_criacao=instante,
            data_efetivacao=instante,
        )
        session.add(transacao)
        session.flush()
        session.add(
            TransacaoFinanceira(valor=10, credito=True, transacao=transacao.id)
        )
        session.add(
            TransaoConta(transacao_id=transacao.id, conta_id=conta["id"])
        )
        ids.append(transacao.id)
    session.commit()

    lista = client.get("/transacoes/", headers=autenticado).json()

    # Empatados em tudo, a ordem tem de ser a do id decrescente — que é a
    # única coisa que os distingue.
    assert [t["id"] for t in lista] == [
        str(i) for i in sorted(ids, reverse=True)
    ]


def test_paginacao_nao_repete_nem_perde_lancamento(client, autenticado, conta):
    esperados = {f"lote-{i:02d}" for i in range(12)}
    for nome in sorted(esperados):
        lancar(client, autenticado, conta["id"], nome, 15)

    vistos = []
    for deslocamento in (0, 5, 10):
        pagina = client.get(
            f"/transacoes/?limite=5&deslocamento={deslocamento}",
            headers=autenticado,
        ).json()
        vistos.extend(t["descricao"] for t in pagina)

    assert len(vistos) == len(set(vistos)), "há lançamento repetido entre páginas"
    assert set(vistos) == esperados, "há lançamento que nenhuma página mostrou"


def test_deslocamento_alem_do_fim_devolve_vazio(client, autenticado, conta):
    lancar(client, autenticado, conta["id"], "unico", 5)

    assert (
        client.get(
            "/transacoes/?limite=10&deslocamento=50", headers=autenticado
        ).json()
        == []
    )


# --- filtros e resumo ------------------------------------------------------


@pytest.fixture
def categorias(client, autenticado, conta, session):
    """Predefinidas semeadas e devolvidas por nome."""
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)
    lista = client.get(
        f"/contas/{conta['id']}/categorias", headers=autenticado
    ).json()
    return {c["nome"]: c["id"] for c in lista}


def lancar_em(client, autenticado, conta, descricao, dia, valor, credito, categoria=None):
    corpo = {
        "descricao": descricao,
        "conta_id": conta["id"],
        "data_efetivacao": f"2026-09-{dia:02d}T10:00:00Z",
        "valor": valor,
        "credito": credito,
    }
    if categoria:
        corpo["categoria_id"] = categoria
    return client.post("/transacoes/", json=corpo, headers=autenticado)


@pytest.fixture
def movimento(client, autenticado, conta, categorias):
    lancar_em(client, autenticado, conta, "Salário", 5, "3000.00", True, categorias["Salário"])
    lancar_em(client, autenticado, conta, "Mercado", 10, "200.00", False, categorias["Alimentação"])
    lancar_em(client, autenticado, conta, "Feira", 20, "150.00", False, categorias["Alimentação"])
    lancar_em(client, autenticado, conta, "Aluguel", 25, "1200.00", False, categorias["Moradia"])
    return categorias


def descricoes(resposta):
    return [t["descricao"] for t in resposta.json()]


def test_filtra_por_categoria(client, autenticado, conta, movimento):
    resposta = client.get(
        f"/transacoes/?categoria_id={movimento['Alimentação']}",
        headers=autenticado,
    )

    assert sorted(descricoes(resposta)) == ["Feira", "Mercado"]


def test_filtra_por_lado(client, autenticado, conta, movimento):
    entradas = client.get("/transacoes/?credito=true", headers=autenticado)
    saidas = client.get("/transacoes/?credito=false", headers=autenticado)

    assert descricoes(entradas) == ["Salário"]
    assert sorted(descricoes(saidas)) == ["Aluguel", "Feira", "Mercado"]


def test_filtra_por_periodo(client, autenticado, conta, movimento):
    resposta = client.get(
        "/transacoes/?desde=2026-09-10&ate=2026-09-20", headers=autenticado
    )

    assert sorted(descricoes(resposta)) == ["Feira", "Mercado"]


def test_o_dia_final_entra_inteiro(client, autenticado, conta, movimento):
    """A armadilha da data: o filtro chega como DIA, a coluna é instante.

    Sem normalizar, "até 25/09" viraria "até 25/09 00:00" e perderia o
    aluguel das 10h — quase o dia inteiro some sem ninguém notar.
    """
    resposta = client.get(
        "/transacoes/?desde=2026-09-25&ate=2026-09-25", headers=autenticado
    )

    assert descricoes(resposta) == ["Aluguel"]


def test_filtros_combinam(client, autenticado, conta, movimento):
    resposta = client.get(
        f"/transacoes/?categoria_id={movimento['Alimentação']}"
        "&desde=2026-09-15&credito=false",
        headers=autenticado,
    )

    assert descricoes(resposta) == ["Feira"]


def test_resumo_soma_o_mesmo_recorte_da_lista(
    client, autenticado, conta, movimento
):
    """Um total que não bate com a lista é pior do que nenhum total."""
    filtro = f"categoria_id={movimento['Alimentação']}"

    lista = client.get(f"/transacoes/?{filtro}", headers=autenticado).json()
    resumo = client.get(
        f"/transacoes/resumo?{filtro}", headers=autenticado
    ).json()

    assert resumo["quantidade"] == len(lista) == 2
    assert float(resumo["saidas"]) == 350.0
    assert float(resumo["entradas"]) == 0.0
    assert float(resumo["saldo"]) == -350.0


def test_resumo_nao_para_na_pagina(client, autenticado, conta, movimento):
    """Somar o que veio na página daria o total DA PÁGINA.

    E a pessoa leria isso como o total do filtro.
    """
    pagina = client.get("/transacoes/?limite=1", headers=autenticado).json()
    resumo = client.get("/transacoes/resumo", headers=autenticado).json()

    assert len(pagina) == 1
    assert resumo["quantidade"] == 4
    assert float(resumo["entradas"]) == 3000.0
    assert float(resumo["saidas"]) == 1550.0


def test_resumo_vazio_soma_zero(client, autenticado, conta, categorias):
    resumo = client.get("/transacoes/resumo", headers=autenticado).json()

    assert resumo["quantidade"] == 0
    assert float(resumo["saldo"]) == 0.0


def test_resumo_so_ve_as_contas_do_usuario(
    client, autenticado, conta, movimento, novo_usuario, navegador_de
):
    """O recorte herda a mesma barreira da lista."""
    estranho = novo_usuario("estranho@gefi.dev", nome="Estranho")

    resumo = navegador_de(estranho.email).get("/transacoes/resumo").json()

    assert resumo["quantidade"] == 0
