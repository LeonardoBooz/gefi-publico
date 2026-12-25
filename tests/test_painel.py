"""Painel anual: o ano inteiro, mês a mês, das contas escolhidas."""

from datetime import date
from decimal import Decimal

import pytest

from src.service.painel import ServicePainel
from tests.test_categorizar import lancar


@pytest.fixture
def casa(client, autenticado):
    return client.post("/contas/", json={"nome": "Casa"}).json()


@pytest.fixture
def viagem(client, autenticado):
    return client.post("/contas/", json={"nome": "Viagem"}).json()


def painel(client, ano=2025, contas=()):
    resposta = client.get("/painel/anual", params={"ano": ano, "contas": [c["id"] for c in contas]})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_ano_fechado_mes_a_mes_com_saldo_acumulado(client, casa):
    lancar(client, casa, "Saldo antigo", "1000.00", credito=True, data="2024-06-10T12:00:00Z")
    lancar(client, casa, "Salário", "3000.00", credito=True, data="2025-01-05T12:00:00Z")
    lancar(client, casa, "Aluguel", "1200.00", data="2025-01-10T12:00:00Z")
    lancar(client, casa, "Aluguel", "1200.00", data="2025-03-10T12:00:00Z")
    # 31/12 às 23h em Brasília já é 1º/1 em UTC: conta no ano de Brasília.
    lancar(client, casa, "Ceia", "100.00", data="2026-01-01T02:00:00Z")

    dados = painel(client, 2025, [casa])

    assert dados["mes_atual"] is None
    jan, fev, mar = dados["meses"][:3]
    assert (Decimal(jan["entradas"]), Decimal(jan["saidas"]), Decimal(jan["saldo_final"])) == (3000, 1200, 2800)
    assert Decimal(fev["saldo_final"]) == 2800 and Decimal(mar["saldo_final"]) == 1600
    dez = dados["meses"][11]
    assert Decimal(dez["saidas"]) == 100 and dez["previsto"] is False
    totais = dados["totais"]
    assert Decimal(totais["saldo_inicial"]) == 1000 and Decimal(totais["saldo_final"]) == 1500
    assert Decimal(totais["saidas"]) == 2500 and Decimal(totais["media_saidas"]) == Decimal("208.33")
    assert Decimal(totais["poupanca"]) == Decimal("0.1667")
    # O ano anterior aparece ao lado, para comparar.
    assert Decimal(painel(client, 2026, [casa])["meses"][5]["entradas_ano_anterior"]) == 0
    assert Decimal(painel(client, 2025, [casa])["meses"][5]["entradas_ano_anterior"]) == 1000


def test_filtro_de_contas(client, casa, viagem):
    lancar(client, casa, "Mercado", "300.00", data="2025-02-10T12:00:00Z")
    lancar(client, viagem, "Passagem", "900.00", data="2025-02-11T12:00:00Z")

    so_casa = painel(client, 2025, [casa])
    todas = painel(client, 2025)

    assert Decimal(so_casa["totais"]["saidas"]) == 300 and so_casa["contas"] == [casa["id"]]
    assert Decimal(todas["totais"]["saidas"]) == 1200
    assert {c["id"] for c in todas["disponiveis"]} >= {casa["id"], viagem["id"]}


def test_conta_dos_outros_nao_entra(client, casa, novo_usuario, navegador_de):
    bia = novo_usuario("bia@gefi.dev", nome="Bia")
    dela = navegador_de(bia.email).post("/contas/", json={"nome": "Da Bia"}).json()

    resposta = client.get("/painel/anual", params={"ano": 2025, "contas": [dela["id"]]})

    assert resposta.status_code == 404


def test_categorias_e_metas(session, client, casa):
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)
    nomes = {c["nome"]: c for c in client.get(f"/contas/{casa['id']}/categorias").json()}
    mercado = nomes["Mercado"]
    lancar(client, casa, "Mercado", "200.00", data="2025-04-10T12:00:00Z", categoria_id=mercado["id"])
    lancar(client, casa, "Sem nada", "50.00", data="2025-04-11T12:00:00Z")
    client.post(f"/contas/{casa['id']}/projetos", json={"nome": "Geladeira", "valor_alvo": "4000.00"})

    dados = painel(client, 2025, [casa])

    saidas = {c["nome"]: c for c in dados["saidas_por_categoria"]}
    assert Decimal(saidas["Sem categoria"]["total"]) == 50
    assert dados["totais"]["sem_categoria"] == 1
    assert Decimal(saidas["Mercado"]["por_mes"][3]) == 200 and saidas["Mercado"]["icone"] == mercado["icone"]
    assert [m["nome"] for m in dados["metas"]] == ["Geladeira"]


def test_ano_corrente_projeta_ate_dezembro(session, client, casa, usuario_confirmado):
    from uuid import UUID

    for mes in (1, 2, 3):
        lancar(client, casa, "Salário", "3000.00", credito=True, data=f"2026-0{mes}-05T12:00:00Z")
        lancar(client, casa, "Contas", "2000.00", data=f"2026-0{mes}-06T12:00:00Z")
    lancar(client, casa, "Salário", "3000.00", credito=True, data="2026-04-05T12:00:00Z")

    dados = ServicePainel(session).anual(
        usuario_confirmado.id, 2026, [UUID(casa["id"])], hoje=date(2026, 4, 15)
    )

    assert dados.mes_atual == 4
    assert [m.previsto for m in dados.meses] == [False] * 4 + [True] * 8
    # Abril ainda andando: conta o real. Maio em diante: a média de jan–mar.
    assert dados.meses[3].saidas == 0 and dados.meses[4].saidas == 2000
    assert dados.totais.saidas == 6000, "o total é só o que aconteceu"
    assert dados.totais.saldo_final == 3000 * 4 - 6000 + 8 * 1000
