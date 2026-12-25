"""Respostas por IA, com um cliente falso no lugar da API da Anthropic.

O que se garante: só responde quem ligou; as ferramentas só enxergam os
caixas da pessoa; e se a API cair, as regras respondem.
"""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from src import config
from src.inteligencia import ia


def texto(t):
    return SimpleNamespace(type="text", text=t)


def ferramenta(nome, entrada=None, ident="t1"):
    return SimpleNamespace(type="tool_use", name=nome, input=entrada or {}, id=ident)


def resposta(*blocos, motivo=None):
    usa = any(b.type == "tool_use" for b in blocos)
    return SimpleNamespace(content=list(blocos), stop_reason=motivo or ("tool_use" if usa else "end_turn"))


class ClienteFalso:
    def __init__(self, roteiro):
        self.roteiro = list(roteiro)
        self.chamadas = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._criar))

    def _criar(self, **kwargs):
        # Cópia rasa: a lista de mensagens cresce depois desta chamada.
        self.chamadas.append({**kwargs, "messages": list(kwargs["messages"])})
        passo = self.roteiro.pop(0)
        if isinstance(passo, Exception):
            raise passo
        return passo


@pytest.fixture
def com_ia(monkeypatch):
    monkeypatch.setattr(config, "IA_HABILITADA", True)

    def instalar(*roteiro):
        cliente = ClienteFalso(roteiro)
        monkeypatch.setattr(ia, "_cliente", lambda: cliente)
        return cliente

    return instalar


@pytest.fixture
def caixa(client, autenticado):
    conta = client.post("/contas/", json={"nome": "Republica"}).json()
    client.post(
        "/transacoes/",
        json={"descricao": "Aporte", "conta_id": conta["id"], "valor": "1000.00",
              "credito": True, "data_efetivacao": "2026-11-01T12:00:00Z"},
    )
    return conta


def conversar(client, pergunta, conta_id=None):
    conversa = client.post("/inteligencia/conversas", json={"conta_id": conta_id}).json()
    resposta_ = client.post(
        f"/inteligencia/conversas/{conversa['id']}/mensagens", json={"texto": pergunta}
    )
    assert resposta_.status_code == 201, resposta_.text
    return conversa["id"], resposta_.json()[1]


def estado_da_ia(client):
    return next(p["estado"] for p in client.get("/inteligencia/provedores").json() if p["id"] == "ia")


def test_sem_chave_fica_em_breve(client, autenticado, monkeypatch):
    monkeypatch.setattr(config, "IA_HABILITADA", False)

    assert estado_da_ia(client) == "em_breve"
    assert client.post("/inteligencia/ia").status_code == 409


def test_ligar_e_desligar(client, autenticado, com_ia):
    assert estado_da_ia(client) == "disponivel"

    assert client.post("/inteligencia/ia").status_code == 204
    assert estado_da_ia(client) == "ativo"

    assert client.delete("/inteligencia/ia").status_code == 204
    assert estado_da_ia(client) == "disponivel"


def test_sem_ligar_quem_responde_sao_as_regras(client, caixa, com_ia):
    cliente = com_ia()

    _, gefi = conversar(client, "Qual é o meu saldo?")

    assert gefi["provedor"] == "regras"
    assert cliente.chamadas == []


def test_ia_usa_ferramenta_e_responde(client, caixa, com_ia):
    client.post("/inteligencia/ia")
    cliente = com_ia(
        resposta(ferramenta("listar_caixas")),
        resposta(texto("Você tem R$ 1.000,00 na Republica.")),
    )

    _, gefi = conversar(client, "quanto tenho?")

    assert gefi["provedor"] == "ia"
    assert gefi["texto"] == "Você tem R$ 1.000,00 na Republica."
    # A segunda volta levou o resultado da ferramenta, com os dados reais.
    resultado = cliente.chamadas[1]["messages"][-1]["content"][0]
    assert resultado["type"] == "tool_result" and not resultado["is_error"]
    assert "Republica" in resultado["content"] and "R$ 1.000,00" in resultado["content"]
    assert cliente.chamadas[0]["model"] == config.IA_MODELO


def test_ferramenta_nao_ve_caixa_alheio(client, caixa, com_ia, novo_usuario, navegador_de):
    outra = navegador_de(novo_usuario("fora@gefi.dev").email)
    alheio = outra.post("/contas/", json={"nome": "Segredo"}).json()
    client.post("/inteligencia/ia")
    cliente = com_ia(
        resposta(ferramenta("buscar_lancamentos", {"conta_id": alheio["id"]})),
        resposta(texto("Não encontrei esse caixa.")),
    )

    conversar(client, "mostra os lançamentos do Segredo")

    resultado = cliente.chamadas[1]["messages"][-1]["content"][0]
    assert resultado["is_error"] is True
    assert "Segredo" not in resultado["content"]


def test_conversa_focada_so_entrega_o_caixa(client, caixa, com_ia):
    client.post("/contas/", json={"nome": "Viagem"})
    client.post("/inteligencia/ia")
    cliente = com_ia(resposta(ferramenta("listar_caixas")), resposta(texto("ok")))

    conversar(client, "saldo?", conta_id=caixa["id"])

    resultado = cliente.chamadas[1]["messages"][-1]["content"][0]["content"]
    assert "Republica" in resultado and "Viagem" not in resultado


def test_historico_vai_junto(client, caixa, com_ia):
    client.post("/inteligencia/ia")
    cliente = com_ia(resposta(texto("Primeira.")), resposta(texto("Segunda.")))
    conversa_id, _ = conversar(client, "oi")

    client.post(f"/inteligencia/conversas/{conversa_id}/mensagens", json={"texto": "e agora?"})

    enviadas = cliente.chamadas[1]["messages"]
    assert enviadas[0] == {"role": "user", "content": "oi"}
    assert enviadas[1] == {"role": "assistant", "content": "Primeira."}
    assert enviadas[2] == {"role": "user", "content": "e agora?"}


def test_se_a_api_cair_as_regras_respondem(client, caixa, com_ia):
    client.post("/inteligencia/ia")
    com_ia(anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com")))

    _, gefi = conversar(client, "Qual é o meu saldo?")

    assert gefi["provedor"] == "regras"
    assert "R$ 1.000,00" in gefi["texto"]


def test_recusa_vira_resposta_educada(client, caixa, com_ia):
    client.post("/inteligencia/ia")
    com_ia(resposta(texto(""), motivo="refusal"))

    _, gefi = conversar(client, "algo estranho")

    assert gefi["provedor"] == "ia"
    assert gefi["texto"].startswith("Não consigo ajudar com isso")


def test_laco_tem_teto(client, caixa, com_ia):
    client.post("/inteligencia/ia")
    cliente = com_ia(*[resposta(ferramenta("listar_caixas", ident=f"t{i}")) for i in range(ia.MAX_VOLTAS)])

    _, gefi = conversar(client, "pensa muito")

    assert len(cliente.chamadas) == ia.MAX_VOLTAS
    assert "por partes" in gefi["texto"]


def test_ia_le_o_ano_inteiro(client, caixa, com_ia):
    """O painel do ano e a retrospectiva também viram ferramenta, com os mesmos números da tela."""
    client.post("/inteligencia/ia")
    cliente = com_ia(
        resposta(ferramenta("painel_do_ano", {"ano": 2026}, ident="a"),
                 ferramenta("retrospectiva_do_ano", {"ano": 2026, "conta_id": caixa["id"]}, ident="b")),
        resposta(texto("Seu ano vai bem.")),
    )

    _, gefi = conversar(client, "como está o meu ano?")

    assert gefi["texto"] == "Seu ano vai bem."
    painel, retro = cliente.chamadas[1]["messages"][-1]["content"]
    assert not painel["is_error"] and not retro["is_error"]
    assert '"entradas_ate_agora": "R$ 1.000,00"' in painel["content"]
    assert '"mes": 11, "entradas": "R$ 1.000,00"' in painel["content"]
    assert '"lancamentos": 1' in retro["content"] and '"entradas": "1000.00"' in retro["content"]


def test_ano_de_caixa_alheio_vira_erro(client, caixa, com_ia, novo_usuario, navegador_de):
    outra = navegador_de(novo_usuario("fora@gefi.dev").email)
    alheio = outra.post("/contas/", json={"nome": "Segredo"}).json()
    client.post("/inteligencia/ia")
    cliente = com_ia(
        resposta(ferramenta("painel_do_ano", {"conta_id": alheio["id"]})),
        resposta(texto("Não encontrei.")),
    )

    conversar(client, "e o ano do Segredo?")

    resultado = cliente.chamadas[1]["messages"][-1]["content"][0]
    assert resultado["is_error"] is True and "Segredo" not in resultado["content"]


def test_ia_le_o_fechamento_do_mes(client, caixa, com_ia):
    client.post("/inteligencia/ia")
    cliente = com_ia(
        resposta(ferramenta("fechamento_do_mes", {"mes": "2026-11", "conta_id": caixa["id"]}, ident="a"),
                 ferramenta("fechamento_do_mes", {"mes": "novembro"}, ident="b")),
        resposta(texto("Novembro fechou no azul.")),
    )

    conversar(client, "como foi novembro?")

    certo, errado = cliente.chamadas[1]["messages"][-1]["content"]
    assert not certo["is_error"] and '"entradas": "1000.00"' in certo["content"]
    assert '"fechado": null' in certo["content"]
    assert errado["is_error"] and "AAAA-MM" in errado["content"]
