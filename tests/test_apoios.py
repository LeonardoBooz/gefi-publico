"""Apoio financeiro e reconhecimento, com o Mercado Pago falso.

Nenhum teste chama a API de verdade. O que se garante: só a leitura no
Mercado Pago aprova; o QR some depois de pago ou vencido; o nível e o
mural respeitam quem não quer aparecer; e o webhook não aprova sozinho.
"""

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from src import config
from src.apoio import mercadopago as mp
from src.apoio import niveis
from src.orm.models import Apoio


class MercadoPagoFalso:
    def __init__(self):
        self.pix_ok = True
        self.preferencia_ok = True
        self.pagamentos: dict[str, list[dict]] = {}
        self.por_id: dict[str, dict] = {}
        self.consultas = 0

    def criar_pix(self, referencia, valor, email, descricao, expira_em, aviso_url):
        if not self.pix_ok:
            raise mp.PagamentoIndisponivel(401)
        return {"id": "111", "copia_e_cola": "00020126PIX-FALSO", "qr_base64": "iVBORw0KGgo="}

    def criar_preferencia(self, referencia, valor, descricao, expira_em, retorno_url, aviso_url):
        if not self.preferencia_ok:
            raise mp.PagamentoIndisponivel(500)
        return {"id": "pref-1", "url": f"https://mercadopago.test/checkout/{referencia}"}

    def pagamentos_da_referencia(self, referencia):
        self.consultas += 1
        return self.pagamentos.get(referencia, [])

    def pagamento(self, pagamento_id):
        return self.por_id.get(pagamento_id, {"id": int(pagamento_id), "status": "pending"})

    def pagar(self, apoio_id, valor, pagamento_id="999"):
        registro = {"id": int(pagamento_id), "status": "approved", "transaction_amount": valor,
                    "external_reference": apoio_id}
        self.pagamentos[apoio_id] = [registro]
        self.por_id[pagamento_id] = registro


@pytest.fixture
def mercado(monkeypatch):
    falso = MercadoPagoFalso()
    monkeypatch.setattr(config, "MERCADOPAGO_ACCESS_TOKEN", "token-de-teste")
    for nome in ("criar_pix", "criar_preferencia", "pagamentos_da_referencia", "pagamento"):
        monkeypatch.setattr(mp, nome, getattr(falso, nome))
    return falso


def apoiar(client, valor="10.00"):
    resposta = client.post("/apoios", json={"valor": valor})
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def vencer(session, apoio_id):
    apoio = session.get(Apoio, apoio_id)
    apoio.expira_em = datetime.now(timezone.utc) - timedelta(minutes=1)
    apoio.verificado_em = None
    session.commit()


# ---------------------------------------------------------------- níveis --


def test_niveis_pelo_total():
    assert niveis.nivel_de(Decimal("0.50")) is None
    assert niveis.nivel_de(Decimal("1")).id == "cofrinho"
    assert niveis.nivel_de(Decimal("99.99")).id == "poupador"
    assert niveis.nivel_de(Decimal("500")).id == "patrono"
    assert niveis.proximo(Decimal("30")).id == "investidor"
    assert niveis.proximo(Decimal("900")) is None


def test_conquistas():
    meses = [datetime(2026, m, 5, tzinfo=timezone.utc) for m in (9, 10, 11)]
    feitas = {c.id: c.conquistada for c in niveis.conquistas([(Decimal(5), q) for q in meses], posicao=101)}
    assert feitas == {"primeiro": True, "pioneiro": False, "fiel": True, "generoso": False}

    feitas = {c.id: c.conquistada for c in niveis.conquistas([(Decimal(50), meses[0])], posicao=3)}
    assert feitas == {"primeiro": True, "pioneiro": True, "fiel": False, "generoso": True}


# --------------------------------------------------------------- criação --


def test_sem_token_fica_desligado(client, autenticado, monkeypatch):
    monkeypatch.setattr(config, "MERCADOPAGO_ACCESS_TOKEN", "")

    assert client.get("/apoios/config").json()["habilitado"] is False
    assert client.post("/apoios", json={"valor": "10.00"}).status_code == 409


def test_cria_pix_com_link_de_reserva(client, autenticado, mercado):
    apoio = apoiar(client)

    assert apoio["situacao"] == "pendente"
    assert apoio["pix_copia_e_cola"] == "00020126PIX-FALSO"
    assert apoio["checkout_url"].startswith("https://mercadopago.test/")


def test_sem_pix_direto_fica_so_o_link(client, autenticado, mercado):
    mercado.pix_ok = False

    apoio = apoiar(client)

    assert apoio["pix_copia_e_cola"] is None
    assert apoio["checkout_url"]


def test_mercado_pago_fora_do_ar_nao_grava_nada(client, session, autenticado, mercado):
    mercado.pix_ok = mercado.preferencia_ok = False

    assert client.post("/apoios", json={"valor": "10.00"}).status_code == 409
    assert session.query(Apoio).count() == 0


@pytest.mark.parametrize("valor", ["0.50", "5000.01", "abc"])
def test_valor_fora_dos_limites(client, autenticado, mercado, valor):
    assert client.post("/apoios", json={"valor": valor}).status_code == 422


# ---------------------------------------------------------- confirmação --


def test_pagamento_aprovado_vira_nivel_e_conquistas(client, session, autenticado, mercado):
    apoio = apoiar(client, "30.00")
    assert client.get(f"/apoios/{apoio['id']}").json()["situacao"] == "pendente"
    # Passados os segundos entre consultas, a tela pergunta de novo.
    session.get(Apoio, apoio["id"]).verificado_em = None
    session.commit()

    mercado.pagar(apoio["id"], 30.0)
    lido = client.get(f"/apoios/{apoio['id']}").json()

    assert lido["situacao"] == "aprovado"
    assert lido["pix_copia_e_cola"] is None  # pago: o QR não volta mais
    meu = client.get("/apoios/meu").json()
    assert Decimal(meu["total"]) == Decimal("30.00")
    assert meu["nivel"]["id"] == "poupador"
    assert meu["proximo"]["id"] == "investidor"
    assert Decimal(meu["falta_para_proximo"]) == Decimal("70.00")
    conquistadas = {c["id"] for c in meu["conquistas"] if c["conquistada"]}
    assert conquistadas == {"primeiro", "pioneiro"}
    assert client.get("/auth/eu").json()["apoio_selo"] == "poupador"


def test_vale_o_valor_pago(client, autenticado, mercado):
    apoio = apoiar(client, "10.00")
    mercado.pagar(apoio["id"], 25.0)

    client.get(f"/apoios/{apoio['id']}")

    assert client.get("/apoios/meu").json()["nivel"]["id"] == "poupador"


def test_consultas_seguidas_nao_martelam_o_mercado_pago(client, autenticado, mercado):
    apoio = apoiar(client)
    for _ in range(5):
        client.get(f"/apoios/{apoio['id']}")

    assert mercado.consultas == 1


def test_vencido_sem_pagamento_expira(client, session, autenticado, mercado):
    apoio = apoiar(client)
    vencer(session, apoio["id"])
    # Passado o prazo, o Mercado Pago cancela o Pix que ninguém pagou.
    mercado.por_id["111"] = {"id": 111, "status": "cancelled", "external_reference": apoio["id"]}

    lido = client.get(f"/apoios/{apoio['id']}").json()

    assert lido["situacao"] == "expirado"
    assert lido["pix_copia_e_cola"] is None


def test_apoio_alheio_nao_se_consulta(client, autenticado, mercado, novo_usuario, navegador_de):
    apoio = apoiar(client)
    outra = navegador_de(novo_usuario("outra@gefi.dev").email)

    assert outra.get(f"/apoios/{apoio['id']}").status_code == 404


# -------------------------------------------------------- reconhecimento --


def test_mural_mostra_nome_e_nivel_nunca_valor(client, autenticado, mercado):
    apoio = apoiar(client, "120.00")
    mercado.pagar(apoio["id"], 120.0)
    client.get(f"/apoios/{apoio['id']}")

    mural = client.get("/apoios/mural").json()

    assert len(mural) == 1
    assert mural[0]["nivel"] == "investidor"
    assert set(mural[0]) == {"nome", "nivel", "nivel_nome", "desde"}
    assert mural[0]["nome"].endswith(".")  # só a inicial do sobrenome


def test_quem_prefere_nao_aparecer_some_do_mural_e_do_selo(client, autenticado, mercado):
    apoio = apoiar(client)
    mercado.pagar(apoio["id"], 10.0)
    client.get(f"/apoios/{apoio['id']}")

    meu = client.put("/apoios/visibilidade", json={"visivel": False}).json()

    assert meu["visivel"] is False
    assert meu["nivel"]["id"] == "cofrinho"  # para si, o nível continua
    assert client.get("/apoios/mural").json() == []
    assert client.get("/auth/eu").json()["apoio_selo"] is None

    client.put("/apoios/visibilidade", json={"visivel": True})
    assert client.get("/auth/eu").json()["apoio_selo"] == "cofrinho"


# --------------------------------------------------------------- webhook --


def test_aviso_aprova_relendo_no_mercado_pago(client, autenticado, mercado):
    apoio = apoiar(client)
    mercado.pagar(apoio["id"], 10.0, pagamento_id="555")

    resposta = client.post("/apoios/aviso?data.id=555&type=payment", json={"data": {"id": "555"}})

    assert resposta.status_code == 200
    assert client.get("/apoios/meu").json()["nivel"]["id"] == "cofrinho"


def test_aviso_falso_nao_aprova(client, autenticado, mercado):
    apoio = apoiar(client)
    # O Mercado Pago diz que o pagamento está pendente, diga o aviso o que disser.
    mercado.por_id["777"] = {"id": 777, "status": "pending", "external_reference": apoio["id"]}

    client.post("/apoios/aviso?data.id=777&type=payment", json={"action": "payment.approved"})

    assert client.get("/apoios/meu").json()["nivel"] is None


def test_aviso_de_outro_topico_so_confirma(client, mercado):
    assert client.post("/apoios/aviso?topic=merchant_order&id=1").status_code == 200


def test_assinatura_do_webhook(client, autenticado, mercado, monkeypatch):
    monkeypatch.setattr(config, "MERCADOPAGO_WEBHOOK_SECRET", "segredo")
    apoio = apoiar(client)
    mercado.pagar(apoio["id"], 10.0, pagamento_id="888")
    url = "/apoios/aviso?data.id=888&type=payment"

    assert client.post(url, headers={"x-signature": "ts=1,v1=errado", "x-request-id": "r1"}).status_code == 401

    v1 = hmac.new(b"segredo", b"id:888;request-id:r1;ts:1;", hashlib.sha256).hexdigest()
    assert client.post(url, headers={"x-signature": f"ts=1,v1={v1}", "x-request-id": "r1"}).status_code == 200
    assert client.get("/apoios/meu").json()["nivel"]["id"] == "cofrinho"


def test_exemplo_nao_apoia(client, mercado):
    client.post("/exemplos/sozinho")

    assert client.post("/apoios", json={"valor": "10.00"}).status_code == 403


def test_limite_por_pessoa(client, autenticado, mercado, com_limites, monkeypatch):
    monkeypatch.setattr(config, "LIMITE_APOIO_USUARIO", (2, 3600))
    apoiar(client)
    apoiar(client)

    assert client.post("/apoios", json={"valor": "10.00"}).status_code == 429


def test_pix_pago_antes_de_a_busca_indexar(client, session, autenticado, mercado):
    apoio = apoiar(client)
    # A busca ainda não acha nada, mas o pagamento do Pix (id 111) já caiu.
    mercado.por_id["111"] = {"id": 111, "status": "approved", "transaction_amount": 10.0,
                             "external_reference": apoio["id"]}

    assert client.get(f"/apoios/{apoio['id']}").json()["situacao"] == "aprovado"


def test_cliente_tenta_de_novo_em_erro_do_servidor(monkeypatch):
    import httpx

    respostas = iter([httpx.Response(500, json={}), httpx.Response(200, json={"results": [{"id": 1}]})])
    transporte = httpx.MockTransport(lambda pedido: next(respostas))
    monkeypatch.setattr(config, "MERCADOPAGO_ACCESS_TOKEN", "t")
    monkeypatch.setattr(mp, "_cliente", lambda: httpx.Client(base_url=mp.BASE, transport=transporte))

    assert mp.pagamentos_da_referencia("x") == [{"id": 1}]


def test_cliente_desiste_depois_da_segunda_falha(monkeypatch):
    import httpx

    transporte = httpx.MockTransport(lambda pedido: httpx.Response(503, json={}))
    monkeypatch.setattr(mp, "_cliente", lambda: httpx.Client(base_url=mp.BASE, transport=transporte))

    with pytest.raises(mp.PagamentoIndisponivel):
        mp.pagamento("1")
