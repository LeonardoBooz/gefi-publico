"""Fechamento do mês: os passos, o resumo, fechar com nota e o lembrete no sino."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from src.orm.models import Notificacao
from src.service import fechamento
from src.service.planos import verificar_ritmo
from tests.test_categorizar import lancar


@pytest.fixture
def casa(client, autenticado):
    return client.post("/contas/", json={"nome": "Casa"}).json()


@pytest.fixture
def categorias(session, client, casa):
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)
    return {c["nome"]: c["id"] for c in client.get(f"/contas/{casa['id']}/categorias").json()}


def ver(client, mes="2026-11-01", contas=()):
    resposta = client.get("/painel/fechamento", params={"mes": mes, "contas": [c["id"] for c in contas]})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def passo(dados, chave):
    return next((p for p in dados["passos"] if p["chave"] == chave), None)


def test_resumo_e_categorias_contra_a_media(client, casa, categorias):
    mercado = categorias["Mercado"]
    for mes in ("08", "09", "10"):
        lancar(client, casa, "Mercado", "300.00", data=f"2026-{mes}-10T12:00:00Z", categoria_id=mercado)
    lancar(client, casa, "Salário", "4000.00", credito=True, data="2026-10-05T12:00:00Z")
    lancar(client, casa, "Salário", "4000.00", credito=True, data="2026-11-05T12:00:00Z")
    lancar(client, casa, "Mercado", "450.00", data="2026-11-10T12:00:00Z", categoria_id=mercado)
    lancar(client, casa, "Pix avulso", "50.00", data="2026-11-20T12:00:00Z")
    lancar(client, casa, "Dezembro", "999.00", data="2026-12-02T12:00:00Z")

    dados = ver(client, contas=[casa])

    assert dados["mes"] == "2026-11-01" and dados["lancamentos"] == 3
    assert (Decimal(dados["entradas"]), Decimal(dados["saidas"]), Decimal(dados["resultado"])) == (4000, 500, 3500)
    assert Decimal(dados["resultado_anterior"]) == 3700
    [cat] = dados["categorias"]
    assert (cat["nome"], Decimal(cat["total"]), Decimal(cat["media"]), Decimal(cat["variacao"])) == ("Mercado", 450, 300, 150)
    categorizar = passo(dados, "categorizar")
    assert categorizar["estado"] == "pendente" and categorizar["pendentes"] == 2, "o salário e o pix"
    assert categorizar["link"] == f"/categorizar?conta={casa['id']}"
    assert dados["pode_fechar"] is True and dados["fechado"] is None
    # Sem depósito, caixa com contribuição ou plano, esses passos nem aparecem.
    assert [p["chave"] for p in dados["passos"]] == ["categorizar"]


def test_deposito_sem_saldo_do_mes_fica_pendente(client, casa):
    deposito = client.post(
        f"/contas/{casa['id']}/depositos",
        json={"nome": "Poupança", "tipo": "poupanca", "valor_inicial": "100.00"},
    ).json()
    pendente = passo(ver(client, "2026-12-01", [casa]), "depositos")
    assert pendente["estado"] == "pendente" and "Poupança" in pendente["texto"]

    client.post(f"/depositos/{deposito['id']}/movimentos",
                json={"tipo": "atualizacao", "valor": "101.00", "data": "2026-12-10T12:00:00Z"})

    assert passo(ver(client, "2026-12-01", [casa]), "depositos")["estado"] == "feito"


def test_contribuicao_atrasada_e_plano_fora(session, client, casa, categorias):
    client.put(f"/contas/{casa['id']}", json={"contribuicao_valor": "200.00", "contribuicao_dia": 10,
                                               "contribuicao_inicio": "2026-11-01"})
    lazer = categorias["Lazer"]
    assert client.put(f"/contas/{casa['id']}/plano/{lazer}", params={"ano": 2026}, json={"valor": "100.00"}).status_code == 204
    lancar(client, casa, "Show", "300.00", data="2026-11-15T12:00:00Z", categoria_id=lazer)
    verificar_ritmo(session, date(2026, 12, 13))

    dados = ver(client, contas=[casa])

    contribuicao = passo(dados, "contribuicoes")
    assert contribuicao["estado"] == "pendente" and "200,00" in contribuicao["texto"]
    assert contribuicao["link"] == f"/contas/{casa['id']}"
    plano = passo(dados, "plano")
    assert plano["estado"] == "atencao" and plano["pendentes"] == 1


def test_fechar_com_nota_e_reabrir(client, casa):
    resposta = client.put("/painel/fechamento/2026-11-17", json={"nota": "  Menos delivery em dezembro. "})
    assert resposta.status_code == 200
    assert resposta.json()["mes"] == "2026-11-01" and resposta.json()["nota"] == "Menos delivery em dezembro."

    dados = ver(client, contas=[casa])
    assert dados["fechado"]["nota"] == "Menos delivery em dezembro."
    assert dados["fechados_no_ano"] == ["2026-11-01"]

    # Fechar de novo só troca a nota.
    client.put("/painel/fechamento/2026-11-01", json={"nota": "Outra"})
    assert ver(client, contas=[casa])["fechado"]["nota"] == "Outra"

    assert client.delete("/painel/fechamento/2026-11-01").status_code == 204
    assert ver(client, contas=[casa])["fechado"] is None
    # O futuro não se fecha.
    assert client.put("/painel/fechamento/2030-01-01", json={}).status_code == 409


def test_lembrete_uma_vez_e_so_para_quem_nao_fechou(session, client, casa, usuario_confirmado):
    lancar(client, casa, "Mercado", "80.00", data="2026-11-10T12:00:00Z")

    assert fechamento.lembrar(session, date(2026, 12, 15)) == 0, "passou da primeira semana"
    assert fechamento.lembrar(session, date(2026, 12, 2)) == 1
    assert fechamento.lembrar(session, date(2026, 12, 3)) == 0, "já lembrou"

    aviso = session.scalars(select(Notificacao).where(Notificacao.tipo == "fechamento")).one()
    assert aviso.titulo == "Hora de fechar novembro" and aviso.link == "/fechamento?mes=2026-11"

    # Fechar marca o lembrete como lido.
    client.put("/painel/fechamento/2026-11-01", json={})
    session.expire_all()
    assert session.get(Notificacao, aviso.id).lida_em is not None
    # Quem já fechou não é lembrado (outubro, por exemplo, sem movimento: ninguém).
    assert fechamento.lembrar(session, date(2026, 11, 2)) == 0
