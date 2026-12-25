"""Plano do ano por categoria: definir, ver o ritmo, avisar no sino."""

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

import src.service.notificacoes as notificacoes
from src.service.painel import ServicePainel
from src.service.planos import verificar_ritmo
from tests.test_categorizar import lancar


@pytest.fixture(autouse=True)
def predefinidas(session):
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)


@pytest.fixture
def emails(monkeypatch):
    enviados = []
    monkeypatch.setattr(notificacoes, "enviar_aviso", lambda d, a, t, l: enviados.append(a))
    return enviados


@pytest.fixture
def casa(client, autenticado):
    return client.post("/contas/", json={"nome": "Casa"}).json()


def categoria(client, conta, nome):
    return next(c for c in client.get(f"/contas/{conta['id']}/categorias").json() if c["nome"] == nome)


def plano(client, conta, ano=2026):
    resposta = client.get(f"/contas/{conta['id']}/plano", params={"ano": ano})
    assert resposta.status_code == 200, resposta.text
    return {i["nome"]: i for i in resposta.json()["itens"]}


def test_definir_ver_e_remover(client, casa):
    delivery = categoria(client, casa, "Delivery")
    lancar(client, casa, "Ifood", "300.00", data="2025-03-10T12:00:00Z", categoria_id=delivery["id"])

    url = f"/contas/{casa['id']}/plano/{delivery['id']}?ano=2026"
    assert client.put(url, json={"valor": "2400.00"}).status_code == 204
    item = plano(client, casa)["Delivery"]
    assert Decimal(item["planejado"]) == 2400 and item["lado"] == "saida"
    assert Decimal(item["ano_anterior"]) == 300
    # Atualizar é o mesmo PUT; valor zero ou negativo não é plano.
    assert client.put(url, json={"valor": "2000.00"}).status_code == 204
    assert Decimal(plano(client, casa)["Delivery"]["planejado"]) == 2000
    assert client.put(url, json={"valor": "0"}).status_code == 422

    assert client.delete(url).status_code == 204
    assert plano(client, casa)["Delivery"]["planejado"] is None


def test_categoria_de_outra_conta_nao_serve(client, casa):
    outra = client.post("/contas/", json={"nome": "Outra"}).json()
    propria = client.post(f"/contas/{outra['id']}/categorias", json={"nome": "Só da outra"}).json()

    resposta = client.put(f"/contas/{casa['id']}/plano/{propria['id']}?ano=2026", json={"valor": "10.00"})

    assert resposta.status_code == 404


def test_painel_traz_o_plano_e_o_ritmo(session, client, casa, usuario_confirmado):
    mercado = categoria(client, casa, "Mercado")
    for mes in (1, 2, 3):
        lancar(client, casa, "Mercado", "500.00", data=f"2026-0{mes}-10T12:00:00Z", categoria_id=mercado["id"])
    client.put(f"/contas/{casa['id']}/plano/{mercado['id']}?ano=2026", json={"valor": "5000.00"})
    # Plano sem gasto nenhum ainda também aparece.
    lazer = categoria(client, casa, "Lazer")
    client.put(f"/contas/{casa['id']}/plano/{lazer['id']}?ano=2026", json={"valor": "1200.00"})

    dados = ServicePainel(session).anual(usuario_confirmado.id, 2026, [UUID(casa["id"])], hoje=date(2026, 4, 15))

    saidas = {c.nome: c for c in dados.saidas_por_categoria}
    assert saidas["Mercado"].planejado == 5000
    assert saidas["Mercado"].media_mensal == 500
    # Jan–mar reais + abril (ainda vazio) + 8 meses na média.
    assert saidas["Mercado"].projetado == 1500 + 8 * 500
    assert saidas["Lazer"].planejado == 1200 and saidas["Lazer"].total == 0


def test_ano_seguinte_abre_previsto_pelo_ritmo_atual(session, client, casa, usuario_confirmado):
    for mes in (9, 10, 11):
        lancar(client, casa, "Salário", "3000.00", credito=True, data=f"2026-{mes:02d}-05T12:00:00Z")
        lancar(client, casa, "Contas", "1000.00", data=f"2026-{mes:02d}-06T12:00:00Z")

    dados = ServicePainel(session).anual(usuario_confirmado.id, 2027, [UUID(casa["id"])], hoje=date(2026, 12, 12))

    assert all(m.previsto for m in dados.meses)
    # A média de jan–nov de 2026 (só set–nov tiveram movimento).
    assert dados.meses[0].entradas == Decimal("818.18")
    assert dados.totais.saldo_inicial == 6000
    assert dados.totais.entradas == 0, "nada aconteceu ainda"
    assert dados.totais.entradas_projetadas == Decimal("9818.18")


def test_aviso_de_ritmo_e_de_estouro_uma_vez_cada(session, client, casa, emails):
    delivery = categoria(client, casa, "Delivery")
    for mes in (1, 2, 3):
        lancar(client, casa, "Ifood", "300.00", data=f"2026-0{mes}-10T12:00:00Z", categoria_id=delivery["id"])
    client.put(f"/contas/{casa['id']}/plano/{delivery['id']}?ano=2026", json={"valor": "2400.00"})

    # Ritmo de R$ 300/mês leva a R$ 3.600 no ano: passa dos R$ 2.400.
    assert verificar_ritmo(session, hoje=date(2026, 4, 2)) == 1
    assert verificar_ritmo(session, hoje=date(2026, 4, 3)) == 0, "o mesmo aviso não se repete"
    [aviso] = client.get("/notificacoes/").json()["itens"]
    assert aviso["tipo"] == "plano_ritmo" and "Delivery" in aviso["titulo"]
    assert any("vai passar do plano" in a for a in emails)

    for mes in range(4, 10):
        lancar(client, casa, "Ifood", "300.00", data=f"2026-0{mes}-10T12:00:00Z", categoria_id=delivery["id"])
    assert verificar_ritmo(session, hoje=date(2026, 9, 20)) == 1
    assert client.get("/notificacoes/").json()["itens"][0]["tipo"] == "plano_estourou"
    assert verificar_ritmo(session, hoje=date(2026, 9, 21)) == 0


def test_em_janeiro_nao_avisa_ritmo(session, client, casa, emails):
    delivery = categoria(client, casa, "Delivery")
    lancar(client, casa, "Ifood", "300.00", data="2026-01-10T12:00:00Z", categoria_id=delivery["id"])
    client.put(f"/contas/{casa['id']}/plano/{delivery['id']}?ano=2026", json={"valor": "2400.00"})

    assert verificar_ritmo(session, hoje=date(2026, 1, 20)) == 0


def test_no_caixa_so_a_tesouraria_define(client, autenticado, novo_usuario, navegador_de):
    conta = client.post("/contas/", json={"nome": "Casa"}).json()
    bia = novo_usuario("bia@gefi.dev", nome="Bia")
    convite = client.post(f"/contas/{conta['id']}/convites", json={"convidado": str(bia.id)}).json()
    dela = navegador_de(bia.email)
    dela.post(f"/convites/{convite['id']}/aceitar")
    mercado = categoria(client, conta, "Mercado")

    assert dela.get(f"/contas/{conta['id']}/plano?ano=2026").json()["pode_editar"] is False
    resposta = dela.put(f"/contas/{conta['id']}/plano/{mercado['id']}?ano=2026", json={"valor": "10.00"})
    assert resposta.status_code == 403
    assert client.get(f"/contas/{conta['id']}/plano?ano=2026").json()["pode_editar"] is True
