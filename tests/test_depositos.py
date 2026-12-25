"""Depósitos de valor: poupança, fundos, aplicações e títulos.

Não são lançamentos, mas todo dinheiro que entra ou sai deles tem o
lançamento correspondente na conta — inclusive o montante inicial.
"""

from decimal import Decimal

import pytest


@pytest.fixture
def conta(client, autenticado):
    return client.get("/contas/pessoal").json()


def saldo(client, conta):
    return Decimal(client.get(f"/contas/{conta['id']}").json()["saldo"])


def lancamentos(client, conta):
    return client.get(f"/transacoes/?conta_id={conta['id']}").json()


def lancar(client, conta, valor, credito, descricao="Pix"):
    return client.post(
        "/transacoes/",
        json={"descricao": descricao, "conta_id": conta["id"],
              "data_efetivacao": "2026-12-01T10:00:00Z", "valor": valor, "credito": credito},
    ).json()


def criar(client, conta, **extra):
    corpo = {"nome": "Reserva de emergencia", "tipo": "poupanca", "valor_inicial": "1000.00", **extra}
    return client.post(f"/contas/{conta['id']}/depositos", json=corpo)


def mover(client, deposito, tipo, valor=None, **extra):
    corpo = {"tipo": tipo, **({"valor": valor} if valor is not None else {}), **extra}
    return client.post(f"/depositos/{deposito['id']}/movimentos", json=corpo)


def test_montante_inicial_cria_a_saida_na_conta(client, conta):
    resposta = criar(client, conta)

    assert resposta.status_code == 201, resposta.text
    deposito = resposta.json()
    assert Decimal(deposito["saldo"]) == Decimal("1000.00")
    assert Decimal(deposito["aportado"]) == Decimal("1000.00")
    [saida] = lancamentos(client, conta)
    assert saida["credito"] is False
    assert saida["descricao"] == "Aporte em Reserva de emergencia"
    assert saldo(client, conta) == Decimal("-1000.00")
    assert deposito["movimentos"][0]["transacao_id"] == saida["id"]


def test_deposito_nao_nasce_do_nada(client, conta):
    resposta = client.post(
        f"/contas/{conta['id']}/depositos", json={"nome": "Fundo", "tipo": "fundo"}
    )
    assert resposta.status_code == 422


def test_montante_inicial_pode_vir_de_saida_ja_lancada(client, conta):
    saida = lancar(client, conta, "500.00", credito=False, descricao="TED para corretora")

    deposito = criar(client, conta, valor_inicial=None, origem_id=saida["id"]).json()

    assert Decimal(deposito["saldo"]) == Decimal("500.00")
    assert [t["id"] for t in lancamentos(client, conta)] == [saida["id"]]
    assert deposito["movimentos"][0]["transacao_descricao"] == "TED para corretora"


def test_origem_precisa_ser_saida_livre_e_do_mesmo_valor(client, conta):
    entrada = lancar(client, conta, "500.00", credito=True)
    saida = lancar(client, conta, "500.00", credito=False)

    assert criar(client, conta, valor_inicial=None, origem_id=entrada["id"]).status_code == 409
    assert criar(client, conta, valor_inicial="400.00", origem_id=saida["id"]).status_code == 409
    assert criar(client, conta, valor_inicial=None, origem_id=saida["id"]).status_code == 201
    # A mesma saída não paga dois depósitos.
    assert criar(client, conta, valor_inicial=None, origem_id=saida["id"]).status_code == 409


def test_aporte_resgate_e_rendimento(client, conta):
    deposito = criar(client, conta).json()

    mover(client, deposito, "aporte", "500.00")
    depois = mover(client, deposito, "atualizacao", "1530.00").json()
    assert Decimal(depois["saldo"]) == Decimal("1530.00")
    assert Decimal(depois["rendimento"]) == Decimal("30.00")
    assert depois["atualizado_em"] is not None

    resgatado = mover(client, deposito, "resgate", "300.00").json()
    assert Decimal(resgatado["saldo"]) == Decimal("1230.00")
    assert Decimal(resgatado["rendimento"]) == Decimal("30.00")
    # 1000 + 500 saíram, 300 voltaram.
    assert saldo(client, conta) == Decimal("-1200.00")


def test_resgate_nao_passa_do_saldo(client, conta):
    deposito = criar(client, conta).json()

    resposta = mover(client, deposito, "resgate", "1000.01")

    assert resposta.status_code == 409
    assert "atualize o saldo" in resposta.json()["detail"]


def test_resgate_pode_apontar_a_entrada_do_extrato(client, conta):
    deposito = criar(client, conta).json()
    entrada = lancar(client, conta, "200.00", credito=True, descricao="Resgate poupanca")

    depois = mover(client, deposito, "resgate", origem_id=entrada["id"]).json()

    assert Decimal(depois["saldo"]) == Decimal("800.00")
    assert len(lancamentos(client, conta)) == 2


def test_lancamento_do_deposito_nao_se_apaga_nem_muda_de_valor(client, conta):
    criar(client, conta)
    [saida] = lancamentos(client, conta)

    assert client.delete(f"/transacoes/{saida['id']}").status_code == 409
    assert client.put(f"/transacoes/{saida['id']}", json={"valor": "1.00"}).status_code == 409
    assert client.put(f"/transacoes/{saida['id']}", json={"descricao": "Poupanca"}).status_code == 200


def test_desfazer_so_o_ultimo_e_leva_o_lancamento_criado(client, conta):
    deposito = criar(client, conta).json()
    primeiro = mover(client, deposito, "aporte", "100.00").json()["movimentos"][0]
    ultimo = mover(client, deposito, "aporte", "50.00").json()["movimentos"][0]
    inicial = client.get(f"/depositos/{deposito['id']}").json()["movimentos"][-1]

    assert client.delete(f"/depositos/{deposito['id']}/movimentos/{primeiro['id']}").status_code == 409
    depois = client.delete(f"/depositos/{deposito['id']}/movimentos/{ultimo['id']}").json()

    assert Decimal(depois["saldo"]) == Decimal("1100.00")
    assert len(lancamentos(client, conta)) == 2
    client.delete(f"/depositos/{deposito['id']}/movimentos/{primeiro['id']}")
    assert client.delete(f"/depositos/{deposito['id']}/movimentos/{inicial['id']}").status_code == 409


def test_encerrar_exige_saldo_zerado(client, conta):
    deposito = criar(client, conta).json()
    assert client.post(f"/depositos/{deposito['id']}/encerrar").status_code == 409

    mover(client, deposito, "resgate", "1000.00")
    encerrado = client.post(f"/depositos/{deposito['id']}/encerrar").json()

    assert encerrado["encerrado_em"] is not None
    assert encerrado["posso_movimentar"] is False
    assert mover(client, deposito, "aporte", "10.00").status_code == 409


def test_excluir_apaga_o_que_o_gefi_criou_e_solta_o_apontado(client, conta):
    saida = lancar(client, conta, "300.00", credito=False)
    deposito = criar(client, conta, valor_inicial=None, origem_id=saida["id"]).json()
    mover(client, deposito, "aporte", "100.00")

    assert client.delete(f"/depositos/{deposito['id']}").status_code == 204

    assert [t["id"] for t in lancamentos(client, conta)] == [saida["id"]]
    assert client.get("/depositos").json() == []


def test_lancamentos_livres_para_apontar(client, conta):
    usada = lancar(client, conta, "300.00", credito=False)
    livre = lancar(client, conta, "80.00", credito=False)
    lancar(client, conta, "90.00", credito=True)
    criar(client, conta, valor_inicial=None, origem_id=usada["id"])

    saidas = client.get(f"/contas/{conta['id']}/depositos/lancamentos-livres?credito=false").json()

    assert [s["id"] for s in saidas] == [livre["id"]]


def test_extrato_adota_o_aporte_criado_pelo_gefi(client, conta):
    import base64
    from datetime import datetime, timedelta, timezone

    criar(client, conta)
    dia = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%d/%m/%Y")
    csv = f"Data,Valor,Identificador,Descrição\n{dia},-1000.00,bbbb-1,Aplicação RDB\n"
    corpo = {"banco": "nubank", "nome_arquivo": "nu.csv",
             "conteudo": base64.b64encode(csv.encode()).decode()}

    assert client.post(f"/contas/{conta['id']}/importacoes", json=corpo).status_code == 201

    assert len(lancamentos(client, conta)) == 1
    assert saldo(client, conta) == Decimal("-1000.00")


def test_caixa_membro_ve_tesouraria_movimenta(client, autenticado, novo_usuario, navegador_de, por_dentro):
    caixa = client.post("/contas/", json={"nome": "Republica"}).json()
    membro = novo_usuario("mem@gefi.dev", nome="Mario")
    por_dentro(caixa["id"], membro.id)
    mario = navegador_de(membro.email)
    deposito = criar(client, caixa, nome="Fundo da casa", tipo="fundo").json()

    [visto] = mario.get("/depositos").json()
    assert visto["id"] == deposito["id"]
    assert visto["posso_movimentar"] is False
    assert mario.get(f"/depositos/{deposito['id']}").status_code == 200
    assert mover(mario, deposito, "aporte", "10.00").status_code == 403
    assert criar(mario, caixa).status_code == 403
    assert mario.delete(f"/depositos/{deposito['id']}").status_code == 403


def test_quem_nao_e_membro_nao_ve(client, conta, navegador_de, novo_usuario):
    deposito = criar(client, conta).json()
    estranho = navegador_de(novo_usuario("x@gefi.dev").email)

    assert estranho.get(f"/depositos/{deposito['id']}").status_code == 404
    assert estranho.get("/depositos").json() == []


def test_data_no_futuro_e_recusada(client, conta):
    deposito = criar(client, conta).json()

    resposta = mover(client, deposito, "aporte", "10.00", data="2999-01-01T00:00:00Z")

    assert resposta.status_code == 409


# --- vincular lançamentos existentes e reconhecer no extrato ----------------


def importar(client, conta, linhas, nome="coop.csv"):
    import base64

    csv = "Data,Valor,Identificador,Descrição\n" + "".join(
        f"{d},{v},{i},{t}\n" for i, (d, v, t) in enumerate(linhas, 1)
    )
    corpo = {"banco": "nubank", "nome_arquivo": nome,
             "conteudo": base64.b64encode(csv.encode()).decode()}
    previa = client.post(f"/contas/{conta['id']}/importacoes/previa", json=corpo).json()
    assert client.post(f"/contas/{conta['id']}/importacoes", json=corpo).status_code == 201
    return previa


def test_saida_existente_vira_aporte_e_aparece_no_lancamento(client, conta):
    deposito = criar(client, conta).json()
    saida = lancar(client, conta, "150.00", credito=False, descricao="Debito automatico")

    depois = mover(client, deposito, "aporte", origem_id=saida["id"]).json()

    assert Decimal(depois["aportado"]) == Decimal("1150.00")
    lida = client.get(f"/transacoes/{saida['id']}").json()
    assert (lida["deposito_id"], lida["deposito_movimento"]) == (deposito["id"], "aporte")
    listada = next(t for t in lancamentos(client, conta) if t["id"] == saida["id"])
    assert listada["deposito_nome"] == "Reserva de emergencia"


def test_debito_automatico_da_cooperativa_vira_aporte_ao_importar(client, conta):
    cotas = criar(client, conta, nome="Cotas Sicoob", tipo="cotas", textos=["cota capital"]).json()
    rdc = criar(client, conta, nome="RDC", tipo="aplicacao", textos=["APLICACAO RDC"]).json()

    previa = importar(client, conta, [
        ("05/11/2026", "-50.00", "DEB. COTA CAPITAL"),
        ("05/11/2026", "-300.00", "Aplicação RDC 123"),
        ("06/11/2026", "-89.90", "MERCADO DO BAIRRO"),
        ("10/11/2026", "200.00", "Resgate aplicacao rdc"),
    ])

    assert [linha["deposito"] for linha in previa["linhas"]] == ["Cotas Sicoob", "RDC", None, "RDC"]
    cotas = client.get(f"/depositos/{cotas['id']}").json()
    rdc = client.get(f"/depositos/{rdc['id']}").json()
    assert Decimal(cotas["aportado"]) == Decimal("1050.00")
    assert (Decimal(rdc["aportado"]), Decimal(rdc["resgatado"])) == (Decimal("1300.00"), Decimal("200.00"))
    assert sum(m["observacao"] == "Reconhecido no extrato" for m in rdc["movimentos"]) == 2


def test_resgate_maior_que_o_saldo_fica_solto(client, conta):
    criar(client, conta, nome="RDC", tipo="aplicacao", textos=["RDC"], valor_inicial="100.00")

    importar(client, conta, [("10/11/2026", "500.00", "RESGATE RDC")])

    resgate = next(t for t in lancamentos(client, conta) if t["descricao"] == "RESGATE RDC")
    assert resgate["deposito_id"] is None


def test_texto_mais_especifico_vence(client, conta):
    geral = criar(client, conta, nome="Cotas", tipo="cotas", textos=["COTA"]).json()
    especial = criar(client, conta, nome="Especial", tipo="cotas", textos=["COTA ESPECIAL"]).json()

    importar(client, conta, [("05/11/2026", "-10.00", "COTA ESPECIAL NOV")])

    assert Decimal(client.get(f"/depositos/{geral['id']}").json()["aportado"]) == Decimal("1000.00")
    assert Decimal(client.get(f"/depositos/{especial['id']}").json()["aportado"]) == Decimal("1010.00")


def test_criar_so_com_o_texto_usa_os_debitos_ja_importados(client, conta):
    importar(client, conta, [
        ("05/09/2026", "-50.00", "DEB COTA CAPITAL"),
        ("05/10/2026", "-50.00", "DEB COTA CAPITAL"),
        ("05/11/2026", "-50.00", "DEB COTA CAPITAL"),
        ("06/11/2026", "-20.00", "PADARIA"),
    ])

    resposta = client.post(
        f"/contas/{conta['id']}/depositos",
        json={"nome": "Cotas", "tipo": "cotas", "textos": ["cota capital"]},
    )

    assert resposta.status_code == 201, resposta.text
    assert Decimal(resposta.json()["aportado"]) == Decimal("150.00")
    assert len(resposta.json()["movimentos"]) == 3


def test_criar_so_com_texto_que_nao_acha_nada_e_recusado(client, conta):
    resposta = client.post(
        f"/contas/{conta['id']}/depositos",
        json={"nome": "Cotas", "tipo": "cotas", "textos": ["cota capital"]},
    )

    assert resposta.status_code == 409
    assert client.get("/depositos").json() == []


def test_reconhecer_depois_vincula_o_historico(client, conta):
    deposito = criar(client, conta).json()
    importar(client, conta, [
        ("05/10/2026", "-30.00", "POUPANCA PROGRAMADA"),
        ("05/11/2026", "-30.00", "POUPANCA PROGRAMADA"),
    ])
    assert client.post(f"/depositos/{deposito['id']}/reconhecer").status_code == 409

    client.put(f"/depositos/{deposito['id']}", json={"textos": ["poupança programada"]})
    resposta = client.post(f"/depositos/{deposito['id']}/reconhecer").json()

    assert (resposta["aportes"], resposta["resgates"]) == (2, 0)
    assert Decimal(resposta["deposito"]["aportado"]) == Decimal("1060.00")
    # De novo não duplica: os dois já estão vinculados.
    assert client.post(f"/depositos/{deposito['id']}/reconhecer").json()["aportes"] == 0


def test_varios_textos_aplicacao_e_resgate(client, conta):
    """Cada banco escreve de um jeito: a aplicação sai com um texto, o resgate volta com outro."""
    rdc = criar(client, conta, nome="RDC", tipo="aplicacao",
                textos=["APLICACAO RDC", "  aplicação rdc ", "RESGATE RDC", "APL. AUTOMATICA"]).json()
    assert rdc["textos"] == ["APLICACAO RDC", "RESGATE RDC", "APL. AUTOMATICA"], "repetido sem acento some"

    importar(client, conta, [
        ("05/11/2026", "-200.00", "APLICACAO RDC 123"),
        ("06/11/2026", "-50.00", "APL. AUTOMATICA"),
        ("20/11/2026", "120.00", "RESGATE RDC 123"),
        ("21/11/2026", "-20.00", "PADARIA"),
    ])

    lido = client.get(f"/depositos/{rdc['id']}").json()
    assert Decimal(lido["aportado"]) == Decimal("1250.00")
    assert Decimal(lido["resgatado"]) == Decimal("120.00")


def test_texto_curto_e_recusado(client, conta):
    resposta = criar(client, conta, textos=["COTA CAPITAL", "PX"])

    assert resposta.status_code == 422
