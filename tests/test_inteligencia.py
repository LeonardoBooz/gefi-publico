"""A inteligência do Gefi: insights por regras e a conversa.

O que importa garantir aqui, além de cada regra acertar a conta, é o
isolamento: um provedor só vê caixas em que a pessoa é membro, e conversa
é de quem a abriu.
"""

from datetime import date

import pytest
from sqlalchemy import func, select

import src.inteligencia.servico as servico
import src.service.contribuicoes as contribuicoes
from src.orm.models import Conversa

HOJE = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def dia_fixo(monkeypatch):
    monkeypatch.setattr(servico, "hoje", lambda: HOJE)
    monkeypatch.setattr(contribuicoes, "hoje", lambda: HOJE)


@pytest.fixture
def caixa(client, autenticado, novo_usuario, navegador_de, por_dentro):
    conta = client.post("/contas/", json={"nome": "Republica"}).json()
    lancar(client, conta["id"], "1000.00", "2026-09-01", credito=True)
    tes = novo_usuario("tes@gefi.dev", nome="Tereza")
    por_dentro(conta["id"], tes.id, papel="tesoureiro")
    mem = novo_usuario("mem@gefi.dev", nome="Mario")
    por_dentro(conta["id"], mem.id)

    class Caixa:
        id = conta["id"]
        dono = client
        tesoureira = navegador_de(tes.email)
        membro = navegador_de(mem.email)
        membro_id = mem.id

    return Caixa


def lancar(cliente, conta_id, valor, dia, credito=False, categoria_id=None):
    resposta = cliente.post(
        "/transacoes/",
        json={"descricao": "x", "conta_id": conta_id, "valor": valor, "credito": credito,
              "data_efetivacao": f"{dia}T15:00:00Z", "categoria_id": categoria_id},
    )
    assert resposta.status_code == 201, resposta.text


def insights(cliente, **params):
    resposta = cliente.get("/inteligencia/insights", params=params)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def titulos(cliente, **params):
    return [i["titulo"] for i in insights(cliente, **params)]


def perguntar(cliente, conversa_id, texto):
    resposta = cliente.post(f"/inteligencia/conversas/{conversa_id}/mensagens", json={"texto": texto})
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


# --- insights -------------------------------------------------------------


def test_categoria_que_subiu_vira_alerta(caixa):
    mercado = caixa.dono.post(f"/contas/{caixa.id}/categorias", json={"nome": "Mercado"}).json()
    lazer = caixa.dono.post(f"/contas/{caixa.id}/categorias", json={"nome": "Lazer"}).json()
    lancar(caixa.dono, caixa.id, "200.00", "2026-11-03", categoria_id=mercado["id"])
    lancar(caixa.dono, caixa.id, "400.00", "2026-12-02", categoria_id=mercado["id"])
    # Subiu 140%, mas só R$ 70: ruído, não aviso.
    lancar(caixa.dono, caixa.id, "50.00", "2026-11-02", categoria_id=lazer["id"])
    lancar(caixa.dono, caixa.id, "120.00", "2026-12-02", categoria_id=lazer["id"])
    # Depois do dia 5 em novembro: fora do "mesmo período".
    lancar(caixa.dono, caixa.id, "900.00", "2026-11-20", categoria_id=mercado["id"])

    achados = insights(caixa.dono, conta_id=caixa.id)

    alerta = next(i for i in achados if i["titulo"] == "Mercado subiu 100%")
    assert alerta["tipo"] == "alerta"
    assert "R$ 400,00" in alerta["texto"] and "R$ 200,00" in alerta["texto"]
    assert alerta["conta_nome"] == "Republica"
    assert not any("Lazer" in t for t in titulos(caixa.dono))


def test_dispensar_some_com_o_insight(caixa):
    lancar(caixa.dono, caixa.id, "100.00", "2026-11-02")
    for _ in range(5):
        lancar(caixa.dono, caixa.id, "1.00", "2026-12-01")
    achado = next(i for i in insights(caixa.dono) if "sem categoria" in i["titulo"])

    resposta = caixa.dono.post("/inteligencia/insights/dispensados", json={"chave": achado["chave"]})
    assert resposta.status_code == 204
    # Dispensar de novo não é erro.
    caixa.dono.post("/inteligencia/insights/dispensados", json={"chave": achado["chave"]})

    assert not any("sem categoria" in t for t in titulos(caixa.dono))
    # Dispensado por quem dispensou, não pelo caixa todo.
    assert any("sem categoria" in t for t in titulos(caixa.tesoureira))


def test_reservas_acima_do_saldo(caixa):
    projeto = caixa.dono.post(
        f"/contas/{caixa.id}/projetos", json={"nome": "Geladeira", "valor_alvo": "800.00"}
    ).json()
    caixa.tesoureira.post(
        f"/projetos/{projeto['id']}/reservas", json={"valor": "800.00", "operacao": "reservar"}
    )
    lancar(caixa.dono, caixa.id, "500.00", "2026-12-03")

    alerta = next(i for i in insights(caixa.membro) if i["titulo"] == "As reservas passaram do saldo")
    assert "Faltam R$ 300,00" in alerta["texto"]
    # E a tesoureira vê que o projeto já tem o valor todo.
    assert "“Geladeira” já tem o valor todo" in titulos(caixa.tesoureira)
    assert "“Geladeira” já tem o valor todo" not in titulos(caixa.membro)


def test_decisao_sem_meu_voto(caixa):
    caixa.dono.put(f"/contas/{caixa.id}", json={"reserva_votacao_acima": "100.00"})
    projeto = caixa.dono.post(f"/contas/{caixa.id}/projetos", json={"nome": "Sofa"}).json()
    pedido = caixa.tesoureira.post(
        f"/projetos/{projeto['id']}/reservas", json={"valor": "500.00", "operacao": "reservar"}
    ).json()
    decisao = caixa.membro.get(f"/decisoes/{pedido['decisao_id']}").json()

    assert "Uma decisão espera o seu voto" in titulos(caixa.membro)

    opcao = decisao["opcoes"][0]["id"]
    resposta = caixa.membro.post(f"/decisoes/{decisao['id']}/votos", json={"preferencias": [opcao]})
    assert resposta.status_code in (200, 201), resposta.text
    assert "Uma decisão espera o seu voto" not in titulos(caixa.membro)


def test_contribuicao_atrasada_e_fila_da_tesouraria(caixa):
    caixa.dono.put(
        f"/contas/{caixa.id}",
        json={"contribuicao_valor": "200.00", "contribuicao_dia": 1,
              "contribuicao_inicio": "2026-11-01"},
    )
    alerta = next(i for i in insights(caixa.membro) if i["titulo"] == "Contribuição atrasada")
    assert "R$ 400,00" in alerta["texto"]

    cobranca = caixa.membro.get(f"/contas/{caixa.id}/contribuicoes/minhas").json()[-1]
    caixa.membro.post(
        f"/contas/{caixa.id}/contribuicoes/{cobranca['id']}/pagamentos", json={"valor": "200.00"}
    )
    assert "1 pagamento(s) para conferir" in titulos(caixa.tesoureira)
    # Administração também é tesouraria; membro comum não confere.
    assert "1 pagamento(s) para conferir" in titulos(caixa.dono)
    assert "1 pagamento(s) para conferir" not in titulos(caixa.membro)


def test_insights_de_caixa_alheio_sao_404(caixa, novo_usuario, navegador_de):
    estranho = navegador_de(novo_usuario("fora@gefi.dev").email)

    assert estranho.get("/inteligencia/insights", params={"conta_id": caixa.id}).status_code == 404
    # Sem foco, os caixas dos outros simplesmente não entram.
    lancar(caixa.dono, caixa.id, "100.00", "2026-11-02")
    for _ in range(5):
        lancar(caixa.dono, caixa.id, "1.00", "2026-12-01")
    assert insights(estranho) == []


# --- conversa -------------------------------------------------------------


def test_conversa_responde_com_numeros_reais(caixa):
    caixa.dono.post("/contas/", json={"nome": "Viagem"})
    conversa = caixa.dono.post("/inteligencia/conversas", json={}).json()
    assert conversa["mensagens"] == []
    assert conversa["sugestoes_iniciais"]

    pergunta, resposta = perguntar(caixa.dono, conversa["id"], "Qual é o meu saldo?")

    assert pergunta["autor"] == "pessoa" and resposta["autor"] == "gefi"
    assert resposta["provedor"] == "regras"
    assert "Republica: R$ 1.000,00" in resposta["texto"]
    assert "Viagem: R$ 0,00" in resposta["texto"]
    assert resposta["acoes"]

    lida = caixa.dono.get(f"/inteligencia/conversas/{conversa['id']}").json()
    assert lida["titulo"] == "Qual é o meu saldo?"
    assert [m["autor"] for m in lida["mensagens"]] == ["pessoa", "gefi"]
    assert caixa.dono.get("/inteligencia/conversas").json()[0]["id"] == conversa["id"]


def test_conversa_focada_fala_so_do_caixa(caixa):
    caixa.dono.post("/contas/", json={"nome": "Viagem"})
    conversa = caixa.dono.post("/inteligencia/conversas", json={"conta_id": caixa.id}).json()

    _, resposta = perguntar(caixa.dono, conversa["id"], "quanto tenho de saldo")

    assert "Republica" in resposta["texto"]
    assert "Viagem" not in resposta["texto"]


def test_pergunta_desconhecida_diz_que_nao_sabe(caixa):
    conversa = caixa.dono.post("/inteligencia/conversas", json={}).json()

    _, resposta = perguntar(caixa.dono, conversa["id"], "Qual a capital da Mongólia?")

    assert resposta["texto"].startswith("Ainda não sei responder isso")
    assert resposta["sugestoes"]


def test_gastos_do_mes_por_categoria(caixa):
    mercado = caixa.dono.post(f"/contas/{caixa.id}/categorias", json={"nome": "Mercado"}).json()
    lancar(caixa.dono, caixa.id, "300.00", "2026-12-02", categoria_id=mercado["id"])
    lancar(caixa.dono, caixa.id, "100.00", "2026-12-03")
    conversa = caixa.dono.post("/inteligencia/conversas", json={"conta_id": caixa.id}).json()

    _, resposta = perguntar(caixa.dono, conversa["id"], "Onde gastei mais?")

    assert "saíram R$ 400,00" in resposta["texto"]
    assert "Mercado: R$ 300,00 (75%)" in resposta["texto"]
    assert "Sem categoria: R$ 100,00 (25%)" in resposta["texto"]


def test_conversa_e_so_de_quem_abriu(caixa):
    conversa = caixa.dono.post("/inteligencia/conversas", json={"conta_id": caixa.id}).json()
    url = f"/inteligencia/conversas/{conversa['id']}"

    assert caixa.membro.get(url).status_code == 404
    assert caixa.membro.post(f"{url}/mensagens", json={"texto": "saldo"}).status_code == 404
    assert caixa.membro.delete(url).status_code == 404
    assert caixa.membro.get("/inteligencia/conversas").json() == []

    assert caixa.dono.delete(url).status_code == 204
    assert caixa.dono.get(url).status_code == 404


def test_nao_abre_conversa_em_caixa_alheio(caixa, novo_usuario, navegador_de):
    estranho = navegador_de(novo_usuario("fora@gefi.dev").email)

    resposta = estranho.post("/inteligencia/conversas", json={"conta_id": caixa.id})

    assert resposta.status_code == 404


def test_quem_sai_do_caixa_perde_a_conversa_focada(caixa, session):
    from src.orm.models import Membros

    conversa = caixa.membro.post("/inteligencia/conversas", json={"conta_id": caixa.id}).json()
    vinculo = session.scalar(
        select(Membros).where(Membros.conta == caixa.id, Membros.membro == caixa.membro_id)
    )
    session.delete(vinculo)
    session.commit()

    resposta = caixa.membro.post(
        f"/inteligencia/conversas/{conversa['id']}/mensagens", json={"texto": "saldo"}
    )
    assert resposta.status_code == 404


def test_excluir_a_conta_apaga_as_conversas(caixa, session):
    from src.service.usuarios import ServiceUsuarios

    conversa = caixa.membro.post("/inteligencia/conversas", json={}).json()
    perguntar(caixa.membro, conversa["id"], "saldo")

    ServiceUsuarios(session).remover(caixa.membro_id)

    restantes = session.scalar(
        select(func.count()).select_from(Conversa).where(Conversa.usuario_id == caixa.membro_id)
    )
    assert restantes == 0


def test_provedores_mostram_o_que_vem_ai(client, autenticado):
    provedores = client.get("/inteligencia/provedores").json()

    estados = {p["id"]: p["estado"] for p in provedores}
    assert estados == {
        "regras": "ativo",
        # Sem ANTHROPIC_API_KEY nos testes: a IA aparece, mas como em breve.
        "ia": "em_breve",
        "inferencia": "em_breve",
        "mcp_gefi": "em_breve",
        "mcp_usuario": "em_breve",
    }
    assert all(p["acessos"] for p in provedores)


def test_tudo_exige_login(client):
    assert client.get("/inteligencia/insights").status_code == 401
    assert client.get("/inteligencia/conversas").status_code == 401
    assert client.get("/inteligencia/provedores").status_code == 401
