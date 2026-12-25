"""Contribuição mensal: configurar, cobrar, declarar, conferir.

O "hoje" é fixado em 05/12/2026 (antes do vencimento, dia 10), com a
contribuição começando em outubro. Assim:

- outubro e novembro já venceram: sem pagamento, ficam "atrasado";
- dezembro ainda não venceu: sem pagamento, fica "a_vencer".
"""

from datetime import date
from decimal import Decimal

import pytest

import src.service.contribuicoes as modulo

HOJE = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def dia_fixo(monkeypatch):
    monkeypatch.setattr(modulo, "hoje", lambda: HOJE)


@pytest.fixture
def avisos(monkeypatch):
    """Os e-mails das notificações (src/service/notificacoes.py)."""
    import src.service.notificacoes as notificacoes

    enviados = []
    monkeypatch.setattr(
        notificacoes, "enviar_aviso", lambda destino, assunto, texto, link: enviados.append((destino, assunto, texto))
    )
    return enviados


@pytest.fixture
def caixa(client, autenticado, novo_usuario, navegador_de, por_dentro):
    """Caixa com contribuição de R$ 200, vencendo dia 10, desde outubro.

    Pessoas: o dono (administrador, `client`), uma tesoureira e um membro.
    """
    conta = client.post("/contas/", json={"nome": "Republica"}).json()
    resposta = client.put(
        f"/contas/{conta['id']}",
        json={"contribuicao_valor": "200.00", "contribuicao_dia": 10,
              "contribuicao_inicio": "2026-10-15"},
    )
    assert resposta.status_code == 200, resposta.text

    tesoureira = novo_usuario("tes@gefi.dev", nome="Tereza")
    por_dentro(conta["id"], tesoureira.id, papel="tesoureiro")
    membro = novo_usuario("mem@gefi.dev", nome="Mario")
    por_dentro(conta["id"], membro.id)

    class Caixa:
        id = conta["id"]
        dono = client
        tes = navegador_de(tesoureira.email)
        mem = navegador_de(membro.email)
        mem_id = str(membro.id)
        tes_id = str(tesoureira.id)

    return Caixa


def minhas(cliente, caixa):
    return {c["competencia"]: c for c in cliente.get(f"/contas/{caixa.id}/contribuicoes/minhas").json()}


def pagar(cliente, caixa, cobranca, valor="200.00", **extra):
    return cliente.post(
        f"/contas/{caixa.id}/contribuicoes/{cobranca['id']}/pagamentos",
        json={"valor": valor, **extra},
    )


def saldo(cliente, caixa):
    return Decimal(cliente.get(f"/contas/{caixa.id}").json()["saldo"])


# --- configuração ---------------------------------------------------------


def test_ligar_exige_dia_e_inicio(client, autenticado):
    conta = client.post("/contas/", json={"nome": "Caixa"}).json()

    resposta = client.put(f"/contas/{conta['id']}", json={"contribuicao_valor": "50.00"})

    assert resposta.status_code == 409
    assert "dia" in resposta.json()["detail"]


def test_inicio_vira_o_dia_1_do_mes(caixa):
    conta = caixa.dono.get(f"/contas/{caixa.id}").json()

    assert conta["contribuicao_inicio"] == "2026-10-01"
    assert Decimal(conta["contribuicao_valor"]) == Decimal("200.00")


def test_dia_fora_de_1_a_28_e_recusado(caixa):
    resposta = caixa.dono.put(f"/contas/{caixa.id}", json={"contribuicao_dia": 31})

    assert resposta.status_code == 422


def test_conta_pessoal_nao_tem_contribuicao(client, autenticado):
    pessoal = client.get("/contas/pessoal").json()

    resposta = client.put(
        f"/contas/{pessoal['id']}",
        json={"contribuicao_valor": "50.00", "contribuicao_dia": 5,
              "contribuicao_inicio": "2026-12-01"},
    )

    assert resposta.status_code == 409


def test_desligada_nao_cobra_ninguem(client, autenticado):
    conta = client.post("/contas/", json={"nome": "Caixa"}).json()

    assert client.get(f"/contas/{conta['id']}/contribuicoes").json() == []


# --- quem deve o quê --------------------------------------------------------


def test_todos_devem_desde_o_inicio_ate_o_mes_corrente(caixa):
    """Todos pagam, inclusive tesouraria e administração."""
    quadro = caixa.mem.get(f"/contas/{caixa.id}/contribuicoes").json()

    assert len(quadro) == 3, "dono, tesoureira e membro"
    assert {c["competencia"] for c in quadro} == {"2026-12-01"}
    assert sorted(minhas(caixa.mem, caixa)) == ["2026-10-01", "2026-11-01", "2026-12-01"]


def test_situacao_pelo_vencimento(caixa):
    meus = minhas(caixa.mem, caixa)

    assert meus["2026-11-01"]["situacao"] == "atrasado"
    assert meus["2026-12-01"]["situacao"] == "a_vencer"
    assert meus["2026-12-01"]["vencimento"] == "2026-12-10"
    assert Decimal(meus["2026-12-01"]["falta"]) == Decimal("200.00")


def test_abrir_de_novo_nao_duplica(caixa):
    minhas(caixa.mem, caixa)
    caixa.dono.get(f"/contas/{caixa.id}/contribuicoes")

    assert len(minhas(caixa.mem, caixa)) == 3


def test_mudar_o_valor_nao_reescreve_o_passado(caixa, monkeypatch):
    minhas(caixa.mem, caixa)
    caixa.dono.put(f"/contas/{caixa.id}", json={"contribuicao_valor": "250.00"})
    monkeypatch.setattr(modulo, "hoje", lambda: date(2027, 1, 5))

    meus = minhas(caixa.mem, caixa)

    assert Decimal(meus["2026-12-01"]["valor_devido"]) == Decimal("200.00")
    assert Decimal(meus["2027-01-01"]["valor_devido"]) == Decimal("250.00")


def test_contribui_desde_do_vinculo_vale(caixa):
    """Quem entrou depois começa a dever no mês que o administrador escolheu."""
    membros = caixa.dono.get(f"/contas/{caixa.id}/membros").json()
    vinculo = next(m for m in membros if m["membro"] == caixa.mem_id)

    caixa.dono.put(
        f"/contas/{caixa.id}/membros/{vinculo['id']}", json={"contribui_desde": "2026-11-20"}
    )

    assert sorted(minhas(caixa.mem, caixa)) == ["2026-11-01", "2026-12-01"]


def test_adiar_o_inicio_nao_apaga_mes_com_pagamento(caixa):
    """O mês já pago é histórico e fica, mesmo antes do novo início."""
    pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-10-01"])
    membros = caixa.dono.get(f"/contas/{caixa.id}/membros").json()
    vinculo = next(m for m in membros if m["membro"] == caixa.mem_id)

    caixa.dono.put(
        f"/contas/{caixa.id}/membros/{vinculo['id']}", json={"contribui_desde": "2026-12-01"}
    )

    assert sorted(minhas(caixa.mem, caixa)) == ["2026-10-01", "2026-12-01"]


def test_trocar_o_papel_sem_mexer_na_contribuicao(caixa):
    membros = caixa.dono.get(f"/contas/{caixa.id}/membros").json()
    vinculo = next(m for m in membros if m["membro"] == caixa.mem_id)

    resposta = caixa.dono.put(
        f"/contas/{caixa.id}/membros/{vinculo['id']}", json={"papel": "tesoureiro"}
    )

    assert resposta.json()["papel"] == "tesoureiro"
    assert resposta.json()["contribui_desde"] is None


# --- declarar, confirmar, contestar ------------------------------------------


def test_declarar_deixa_aguardando_e_avisa_a_tesouraria(caixa, avisos):
    dezembro = minhas(caixa.mem, caixa)["2026-12-01"]

    resposta = pagar(caixa.mem, caixa, dezembro, observacao="PIX de manhã")

    assert resposta.status_code == 201
    assert resposta.json()["situacao"] == "declarado"
    assert minhas(caixa.mem, caixa)["2026-12-01"]["situacao"] == "aguardando"
    assert {destino for destino, _, _ in avisos} == {"tes@gefi.dev", "ana@gefi.dev"}
    assert "Mario" in avisos[0][1]


def test_confirmar_gera_a_entrada_no_caixa(caixa):
    antes = saldo(caixa.dono, caixa)
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()

    fila = caixa.tes.get(f"/contas/{caixa.id}/pagamentos").json()
    resposta = caixa.tes.post(f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/confirmar", json={})

    assert [p["id"] for p in fila] == [pagamento["id"]]
    assert resposta.status_code == 200
    assert resposta.json()["situacao"] == "confirmado"
    assert resposta.json()["autoconfirmado"] is False
    assert saldo(caixa.dono, caixa) == antes + Decimal("200.00")
    assert minhas(caixa.mem, caixa)["2026-12-01"]["situacao"] == "em_dia"
    assert caixa.tes.get(f"/contas/{caixa.id}/pagamentos").json() == []

    entrada = caixa.dono.get(f"/transacoes/{resposta.json()['transacao_id']}").json()
    assert entrada["credito"] is True
    assert entrada["descricao"] == "Contribuição Mario 12/2026"


def test_confirmar_valor_menor_deixa_parcial(caixa):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()

    caixa.tes.post(
        f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/confirmar",
        json={"valor_recebido": "150.00"},
    )

    dezembro = minhas(caixa.mem, caixa)["2026-12-01"]
    assert dezembro["situacao"] == "parcial"
    assert Decimal(dezembro["falta"]) == Decimal("50.00")


def test_dois_pagamentos_somam(caixa):
    """Metade agora, metade depois."""
    for _ in range(2):
        cobranca = minhas(caixa.mem, caixa)["2026-11-01"]
        pagamento = pagar(caixa.mem, caixa, cobranca, valor="100.00").json()
        caixa.tes.post(f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/confirmar", json={})

    assert minhas(caixa.mem, caixa)["2026-11-01"]["situacao"] == "em_dia"


def test_contestar_exige_motivo_e_avisa_quem_declarou(caixa, avisos):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-11-01"]).json()
    avisos.clear()

    sem_motivo = caixa.tes.post(
        f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/contestar", json={"motivo": ""}
    )
    resposta = caixa.tes.post(
        f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/contestar",
        json={"motivo": "Não achei no extrato"},
    )

    assert sem_motivo.status_code == 422
    assert resposta.json()["situacao"] == "contestado"
    novembro = minhas(caixa.mem, caixa)["2026-11-01"]
    assert novembro["situacao"] == "atrasado", "contestado não conta"
    assert novembro["pagamentos"][0]["motivo"] == "Não achei no extrato"
    assert avisos == [
        ("mem@gefi.dev", "Seu pagamento em Republica foi contestado", avisos[0][2])
    ]
    assert "Não achei no extrato" in avisos[0][2]


def test_depois_de_contestado_declara_de_novo(caixa):
    cobranca = minhas(caixa.mem, caixa)["2026-11-01"]
    primeiro = pagar(caixa.mem, caixa, cobranca).json()
    caixa.tes.post(
        f"/contas/{caixa.id}/pagamentos/{primeiro['id']}/contestar", json={"motivo": "Valor errado"}
    )

    assert pagar(caixa.mem, caixa, cobranca).status_code == 201
    assert minhas(caixa.mem, caixa)["2026-11-01"]["situacao"] == "aguardando"


def test_nao_confere_duas_vezes(caixa):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    url = f"/contas/{caixa.id}/pagamentos/{pagamento['id']}"
    caixa.tes.post(f"{url}/confirmar", json={})

    assert caixa.tes.post(f"{url}/confirmar", json={}).status_code == 409
    assert caixa.tes.post(f"{url}/contestar", json={"motivo": "Ops"}).status_code == 409


# --- quem pode o quê ---------------------------------------------------------


def test_membro_nao_declara_pelo_outro(caixa):
    da_tesoureira = minhas(caixa.tes, caixa)["2026-12-01"]

    resposta = pagar(caixa.mem, caixa, da_tesoureira)

    assert resposta.status_code == 403


def test_membro_nao_marca_como_ja_recebido(caixa):
    resposta = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"], ja_recebido=True)

    assert resposta.status_code == 403


def test_tesouraria_registra_pelo_outro_ja_confirmado(caixa, avisos):
    """Dinheiro em mão: nasce confirmado, sem passar pela fila."""
    do_membro = minhas(caixa.mem, caixa)["2026-10-01"]

    resposta = pagar(caixa.tes, caixa, do_membro)

    assert resposta.status_code == 201
    assert resposta.json()["situacao"] == "confirmado"
    assert resposta.json()["autoconfirmado"] is False
    assert minhas(caixa.mem, caixa)["2026-10-01"]["situacao"] == "em_dia"
    # Nada vai para a fila da tesouraria; quem pagou só fica sabendo.
    assert [(d, a) for d, a, _ in avisos] == [("mem@gefi.dev", "Pagamento confirmado em Republica")]


def test_quem_confirma_o_proprio_fica_marcado(caixa):
    """Tesoureira única: pode, mas todos veem que foi autoconfirmado."""
    meu = minhas(caixa.tes, caixa)["2026-12-01"]
    pagamento = pagar(caixa.tes, caixa, meu).json()
    assert pagamento["situacao"] == "declarado", "o próprio, sem ja_recebido, vai para a fila"

    resposta = caixa.tes.post(f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/confirmar", json={})

    assert resposta.json()["autoconfirmado"] is True
    quadro = caixa.mem.get(f"/contas/{caixa.id}/contribuicoes").json()
    dela = next(c for c in quadro if c["usuario"]["id"] == caixa.tes_id)
    assert dela["pagamentos"][0]["autoconfirmado"] is True


def test_contribuicao_de_outro_caixa_e_404(caixa, client, autenticado):
    outro = client.post("/contas/", json={"nome": "Outro caixa"}).json()
    do_membro = minhas(caixa.mem, caixa)["2026-12-01"]

    resposta = client.post(
        f"/contas/{outro['id']}/contribuicoes/{do_membro['id']}/pagamentos",
        json={"valor": "10.00"},
    )

    assert resposta.status_code == 404


# --- o que a contribuição segura ----------------------------------------------


def test_entrada_da_contribuicao_nao_pode_ser_apagada(caixa):
    pagamento = pagar(caixa.tes, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()

    resposta = caixa.dono.delete(f"/transacoes/{pagamento['transacao_id']}")

    assert resposta.status_code == 409
    assert "contribuição" in resposta.json()["detail"]


def test_caixa_so_com_cobrancas_pendentes_pode_ser_removido(caixa):
    pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"])

    assert caixa.dono.delete(f"/contas/{caixa.id}").status_code == 204


# --- convite ----------------------------------------------------------------


def test_convite_leva_o_mes_de_inicio(caixa, novo_usuario, navegador_de):
    nova = novo_usuario("nova@gefi.dev", nome="Nina")
    convite = caixa.dono.post(
        f"/contas/{caixa.id}/convites",
        json={"convidado": str(nova.id), "contribui_desde": "2026-11-17"},
    ).json()
    assert convite["contribui_desde"] == "2026-11-01"

    nina = navegador_de(nova.email)
    vinculo = nina.post(f"/convites/{convite['id']}/aceitar").json()

    assert vinculo["contribui_desde"] == "2026-11-01"
    assert sorted(minhas(nina, caixa)) == ["2026-11-01", "2026-12-01"]


def test_sem_mes_no_convite_comeca_no_mes_seguinte(caixa, novo_usuario, navegador_de):
    nova = novo_usuario("nova@gefi.dev", nome="Nina")
    convite = caixa.dono.post(
        f"/contas/{caixa.id}/convites", json={"convidado": str(nova.id)}
    ).json()

    nina = navegador_de(nova.email)
    vinculo = nina.post(f"/convites/{convite['id']}/aceitar").json()

    assert vinculo["contribui_desde"] == "2027-01-01"
    assert minhas(nina, caixa) == {}


# --- de onde saiu o dinheiro ------------------------------------------------


def pessoal(cliente):
    return cliente.get("/contas/pessoal").json()


def lancamentos(cliente, conta_id):
    return cliente.get(f"/transacoes/?conta_id={conta_id}").json()


def saida_em(cliente, conta_id, valor="200.00", descricao="Pix para a republica"):
    from datetime import datetime, timezone

    agora_ = datetime.now(timezone.utc).isoformat()
    return cliente.post(
        "/transacoes/",
        json={"descricao": descricao, "conta_id": conta_id, "data_efetivacao": agora_,
              "valor": valor, "credito": False},
    ).json()


def confirmar(caixa, pagamento, **corpo):
    return caixa.tes.post(f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/confirmar", json=corpo)


def test_sem_origem_confirmar_cria_a_saida_em_minhas_financas(caixa):
    conta = pessoal(caixa.mem)
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    assert pagamento["origem_registrada"] is False

    confirmado = confirmar(caixa, pagamento, valor_recebido="180.00").json()

    assert confirmado["origem_registrada"] is True
    [saida] = lancamentos(caixa.mem, conta["id"])
    assert saida["credito"] is False
    assert Decimal(saida["valor"]) == Decimal("180.00")
    assert saida["descricao"] == "Contribuição Republica 12/2026"
    assert Decimal(pessoal(caixa.mem)["saldo"]) == Decimal("-180.00")


def test_tesouraria_registrando_em_mao_tambem_cria_a_saida(caixa):
    conta = pessoal(caixa.mem)
    dezembro = caixa.tes.get(f"/contas/{caixa.id}/contribuicoes").json()
    cobranca = next(c for c in dezembro if c["usuario"]["id"] == caixa.mem_id)

    pagar(caixa.tes, caixa, cobranca)

    assert [t["credito"] for t in lancamentos(caixa.mem, conta["id"])] == [False]


def test_origem_apontada_e_vinculada_sem_criar_outra(caixa):
    conta = pessoal(caixa.mem)
    saida = saida_em(caixa.mem, conta["id"])
    dezembro = minhas(caixa.mem, caixa)["2026-12-01"]

    pagamento = pagar(caixa.mem, caixa, dezembro, origem_id=saida["id"]).json()
    assert pagamento["origem_registrada"] is True
    confirmar(caixa, pagamento)

    assert [t["id"] for t in lancamentos(caixa.mem, conta["id"])] == [saida["id"]]


def test_sugere_saidas_livres_com_o_valor_devido_primeiro(caixa):
    conta = pessoal(caixa.mem)
    outra = saida_em(caixa.mem, conta["id"], "35.00", "Mercado")
    certa = saida_em(caixa.mem, conta["id"], "200.00")
    saida_em(caixa.mem, conta["id"], "999.00", "Aluguel")
    novembro, dezembro = (minhas(caixa.mem, caixa)[m] for m in ("2026-11-01", "2026-12-01"))
    url = f"/contas/{caixa.id}/contribuicoes/{dezembro['id']}/origens"

    sugestoes = caixa.mem.get(url).json()
    assert sugestoes[0]["id"] == certa["id"]
    assert outra["id"] in [s["id"] for s in sugestoes]

    pagar(caixa.mem, caixa, novembro, origem_id=certa["id"])
    assert certa["id"] not in [s["id"] for s in caixa.mem.get(url).json()]
    # E a mesma saída não paga dois meses.
    assert pagar(caixa.mem, caixa, dezembro, origem_id=certa["id"]).status_code == 409
    # Só quem deve vê as próprias saídas.
    assert caixa.tes.get(url).status_code == 403


def test_origem_tem_de_ser_saida_da_propria_conta_pessoal(caixa, client):
    dezembro = minhas(caixa.mem, caixa)["2026-12-01"]
    alheia = saida_em(client, pessoal(client)["id"])
    entrada = caixa.mem.post(
        "/transacoes/",
        json={"descricao": "Salario", "conta_id": pessoal(caixa.mem)["id"],
              "data_efetivacao": "2026-12-01T10:00:00Z", "valor": "200.00", "credito": True},
    ).json()

    assert pagar(caixa.mem, caixa, dezembro, origem_id=alheia["id"]).status_code == 404
    assert pagar(caixa.mem, caixa, dezembro, origem_id=entrada["id"]).status_code == 409


def test_tesouraria_nao_aponta_origem_pelo_outro(caixa):
    dezembro = caixa.tes.get(f"/contas/{caixa.id}/contribuicoes").json()
    cobranca = next(c for c in dezembro if c["usuario"]["id"] == caixa.mem_id)
    saida = saida_em(caixa.mem, pessoal(caixa.mem)["id"])

    assert pagar(caixa.tes, caixa, cobranca, origem_id=saida["id"]).status_code == 403


def test_contestar_solta_a_origem(caixa):
    saida = saida_em(caixa.mem, pessoal(caixa.mem)["id"])
    dezembro = minhas(caixa.mem, caixa)["2026-12-01"]
    pagamento = pagar(caixa.mem, caixa, dezembro, origem_id=saida["id"]).json()

    caixa.tes.post(f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/contestar", json={"motivo": "Nao caiu"})

    assert pagar(caixa.mem, caixa, dezembro, origem_id=saida["id"]).status_code == 201


def test_apagar_a_propria_saida_nao_desfaz_o_que_o_caixa_recebeu(caixa):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    confirmar(caixa, pagamento)
    [saida] = lancamentos(caixa.mem, pessoal(caixa.mem)["id"])

    assert caixa.mem.delete(f"/transacoes/{saida['id']}").status_code == 204
    assert minhas(caixa.mem, caixa)["2026-12-01"]["situacao"] == "em_dia"


def test_extrato_que_chega_depois_adota_a_saida_criada(caixa):
    import base64
    from datetime import datetime, timedelta, timezone

    conta = pessoal(caixa.mem)
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    confirmar(caixa, pagamento)
    pago_em = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%d/%m/%Y")
    csv = (
        "Data,Valor,Identificador,Descrição\n"
        f"{pago_em},-200.00,aaaa-0001,Transferência enviada pelo Pix - TEREZA\n"
        f"{pago_em},-50.00,aaaa-0002,Compra no débito - PADARIA\n"
    )
    corpo = {"banco": "nubank", "nome_arquivo": "nu.csv",
             "conteudo": base64.b64encode(csv.encode()).decode()}

    previa = caixa.mem.post(f"/contas/{conta['id']}/importacoes/previa", json=corpo).json()
    assert (previa["novas"], previa["conciliadas"]) == (1, 1)
    assert previa["saidas"] == "50.00"
    assert previa["linhas"][0]["conciliada_com"] == "Contribuição Republica 12/2026"

    assert caixa.mem.post(f"/contas/{conta['id']}/importacoes", json=corpo).status_code == 201
    depois = lancamentos(caixa.mem, conta["id"])
    assert sorted(Decimal(t["valor"]) for t in depois) == [Decimal("50.00"), Decimal("200.00")]
    assert Decimal(pessoal(caixa.mem)["saldo"]) == Decimal("-250.00")


# --- comprovante do pagamento ------------------------------------------------
# Cifrado de ponta a ponta: tests/cofre_cliente.py faz o papel do navegador.

PDF_BRUTO = b"%PDF-1.7\nPix 200,00 conta 98765-4\n%%EOF"


@pytest.fixture
def cofres(caixa):
    from tests.cofre_cliente import Cofre

    class Cofres:
        dono = Cofre(caixa.dono)
        tes = Cofre(caixa.tes)
        mem = Cofre(caixa.mem)

    return Cofres


@pytest.fixture
def outro_membro(caixa, novo_usuario, navegador_de, por_dentro):
    from tests.cofre_cliente import Cofre

    pessoa = novo_usuario("outro@gefi.dev", nome="Olga")
    por_dentro(caixa.id, pessoa.id)
    navegador = navegador_de(pessoa.email)
    Cofre(navegador)
    return navegador


def comprovante(cofre, caixa, pagamento, conteudo=PDF_BRUTO, mime="application/pdf"):
    url = f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/anexos"
    arquivo = cofre.cifrar(f"{url}/destinatarios", conteudo, mime)
    tipo = "documento" if mime == "application/pdf" else "imagem"
    return cofre.cliente.post(url, json={"tipo": tipo, "titulo": "Pix", "arquivo": arquivo})


def test_quem_paga_anexa_o_comprovante_e_a_tesouraria_confere(caixa, cofres, outro_membro):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    url = f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/anexos"

    # Cifrado só para os dois lados: quem pagou e a tesouraria (dono e tesoureira).
    destinos = {d["nome"] for d in caixa.mem.get(f"{url}/destinatarios").json()}
    assert destinos == {"Mario Silva", "Tereza Silva", "Ana Souza"}
    assert comprovante(cofres.mem, caixa, pagamento).status_code == 201
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    assert comprovante(cofres.mem, caixa, pagamento, png, "image/png").status_code == 201

    [na_fila] = caixa.tes.get(f"/contas/{caixa.id}/pagamentos").json()
    assert na_fila["comprovantes"] == 2
    anexos = caixa.tes.get(url).json()
    assert [a["tipo"] for a in anexos] == ["documento", "imagem"]
    assert cofres.tes.abrir(anexos[0]) == PDF_BRUTO
    assert cofres.dono.abrir(anexos[1]) == png


def test_outro_membro_nao_ve_o_comprovante(caixa, cofres, outro_membro):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    anexo = comprovante(cofres.mem, caixa, pagamento).json()
    url = f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/anexos"

    assert "Olga Silva" not in {d["nome"] for d in caixa.mem.get(f"{url}/destinatarios").json()}
    assert outro_membro.get(url).status_code == 403
    assert outro_membro.get(f"{url}/destinatarios").status_code == 403
    assert outro_membro.post(url, json={"tipo": "link", "url": "https://a.com"}).status_code == 403
    assert outro_membro.get(anexo["url"]).status_code == 404
    assert outro_membro.delete(f"/anexos/{anexo['id']}").status_code == 404


def test_depois_de_conferido_quem_pagou_nao_troca_o_comprovante(caixa, cofres):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    anexo = comprovante(cofres.mem, caixa, pagamento).json()
    confirmar(caixa, pagamento)

    assert comprovante(cofres.mem, caixa, pagamento).status_code == 409
    assert caixa.mem.delete(f"/anexos/{anexo['id']}").status_code == 409
    # A tesouraria ainda anexa (o recibo do que recebeu em mão, por exemplo).
    assert comprovante(cofres.tes, caixa, pagamento).status_code == 201


def test_pagamento_de_outro_caixa_e_404(caixa, cofres, client):
    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    outro = client.post("/contas/", json={"nome": "Outro"}).json()

    resposta = client.get(f"/contas/{outro['id']}/pagamentos/{pagamento['id']}/anexos")

    assert resposta.status_code == 404


def test_caixa_com_comprovante_pendente_pode_ser_removido(caixa, cofres, session):
    from src.orm.models import Anexo

    pagamento = pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"]).json()
    anexo = comprovante(cofres.mem, caixa, pagamento).json()

    assert caixa.dono.delete(f"/contas/{caixa.id}").status_code == 204
    session.expire_all()
    assert session.get(Anexo, anexo["id"]) is None


# --- uma declaração aberta por mês ---------------------------------------------
# Bug: várias declarações abertas no mesmo mês, e confirmar todas lançava o
# dinheiro em dobro no caixa.


def contestar(caixa, pagamento):
    return caixa.tes.post(
        f"/contas/{caixa.id}/pagamentos/{pagamento['id']}/contestar", json={"motivo": "Não achei"}
    )


def fila(caixa):
    return caixa.tes.get(f"/contas/{caixa.id}/pagamentos").json()


def test_segunda_declaracao_com_a_primeira_na_fila_e_recusada(caixa):
    cobranca = minhas(caixa.mem, caixa)["2026-12-01"]

    assert pagar(caixa.mem, caixa, cobranca).status_code == 201
    segunda = pagar(caixa.mem, caixa, cobranca)

    assert segunda.status_code == 409
    assert "espere a tesouraria" in segunda.json()["detail"]
    assert len(fila(caixa)) == 1


def test_tesouraria_nao_registra_por_cima_de_declaracao_na_fila(caixa):
    cobranca = minhas(caixa.mem, caixa)["2026-12-01"]
    primeira = pagar(caixa.mem, caixa, cobranca).json()
    contestar(caixa, primeira)
    corrigida = pagar(caixa.mem, caixa, cobranca).json()

    registro = pagar(caixa.tes, caixa, cobranca)

    assert registro.status_code == 409
    assert "confirme ou conteste" in registro.json()["detail"]
    assert confirmar(caixa, corrigida).status_code == 200
    mes = minhas(caixa.mem, caixa)["2026-12-01"]
    assert mes["situacao"] == "em_dia"
    entradas = [t for t in caixa.tes.get(f"/transacoes/?conta_id={caixa.id}").json()
                if t["descricao"].startswith("Contribuição")]
    assert len(entradas) == 1
    assert fila(caixa) == []


def test_contestada_pode_ser_declarada_de_novo(caixa):
    cobranca = minhas(caixa.mem, caixa)["2026-12-01"]
    contestar(caixa, pagar(caixa.mem, caixa, cobranca).json())

    assert pagar(caixa.mem, caixa, cobranca).status_code == 201
    assert len(fila(caixa)) == 1


def test_mes_quitado_nao_recebe_declaracao(caixa):
    cobranca = minhas(caixa.mem, caixa)["2026-12-01"]
    confirmar(caixa, pagar(caixa.mem, caixa, cobranca).json())

    assert pagar(caixa.mem, caixa, cobranca).status_code == 409
    assert pagar(caixa.tes, caixa, cobranca).status_code == 409
    assert fila(caixa) == []


def test_parcelado_continua_valendo(caixa):
    cobranca = minhas(caixa.mem, caixa)["2026-12-01"]
    confirmar(caixa, pagar(caixa.mem, caixa, cobranca, valor="80.00").json())

    resto = pagar(caixa.mem, caixa, cobranca, valor="120.00")

    assert resto.status_code == 201
    confirmar(caixa, resto.json())
    assert minhas(caixa.mem, caixa)["2026-12-01"]["situacao"] == "em_dia"


def test_o_banco_segura_duas_abertas_mesmo_sem_o_servico(caixa, session):
    import pytest as _pytest
    from sqlalchemy.exc import IntegrityError

    from src.orm.models import PagamentoContribuicao

    cobranca = minhas(caixa.mem, caixa)["2026-12-01"]
    pagar(caixa.mem, caixa, cobranca)
    session.add(PagamentoContribuicao(contribuicao_id=cobranca["id"], valor_declarado="200.00",
                                      declarado_por=caixa.mem_id))
    with _pytest.raises(IntegrityError):
        session.flush()
    session.rollback()
