"""Reserva direta em projeto, e a votação acima do limite do caixa.

Antes, a única forma de pôr dinheiro num projeto era uma decisão aprovada:
guardar R$ 50 para a viagem virava uma assembleia. Agora a tesouraria
reserva direto, e o caixa escolhe a partir de quanto a reserva precisa de
votação.
"""

from decimal import Decimal

import pytest


@pytest.fixture
def caixa(client, autenticado, novo_usuario, navegador_de, por_dentro):
    """Caixa com R$ 1.000, um projeto, uma tesoureira e um membro."""
    conta = client.post("/contas/", json={"nome": "Republica"}).json()
    client.post(
        "/transacoes/",
        json={"descricao": "Aporte", "conta_id": conta["id"],
              "data_efetivacao": "2026-09-01T10:00:00Z", "valor": "1000.00", "credito": True},
    )
    projeto = client.post(
        f"/contas/{conta['id']}/projetos", json={"nome": "Geladeira", "valor_alvo": "800.00"}
    ).json()
    tes = novo_usuario("tes@gefi.dev", nome="Tereza")
    por_dentro(conta["id"], tes.id, papel="tesoureiro")
    mem = novo_usuario("mem@gefi.dev", nome="Mario")
    por_dentro(conta["id"], mem.id)

    class Caixa:
        id = conta["id"]
        projeto_id = projeto["id"]
        dono = client
        tesoureira = navegador_de(tes.email)
        membro = navegador_de(mem.email)

    return Caixa


def reservar(cliente, caixa, valor, operacao="reservar", **extra):
    return cliente.post(
        f"/projetos/{caixa.projeto_id}/reservas",
        json={"valor": valor, "operacao": operacao, **extra},
    )


def numeros(caixa):
    conta = caixa.dono.get(f"/contas/{caixa.id}").json()
    projeto = caixa.dono.get(f"/projetos/{caixa.projeto_id}").json()
    return Decimal(projeto["reservado"]), Decimal(conta["reservado"]), Decimal(conta["livre"])


def test_tesouraria_reserva_direto(caixa):
    resposta = reservar(caixa.tesoureira, caixa, "300.00", motivo="Primeira parcela")

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["decisao_id"] is None
    assert Decimal(corpo["reserva"]["valor"]) == Decimal("300.00")
    assert corpo["reserva"]["feita_por"]["nome"] == "Tereza"
    assert numeros(caixa) == (Decimal("300"), Decimal("300"), Decimal("700"))


def test_liberar_devolve_ao_livre(caixa):
    reservar(caixa.tesoureira, caixa, "300.00")

    resposta = reservar(caixa.tesoureira, caixa, "100.00", operacao="liberar")

    assert resposta.status_code == 201
    assert Decimal(resposta.json()["reserva"]["valor"]) == Decimal("-100.00")
    assert numeros(caixa) == (Decimal("200"), Decimal("200"), Decimal("800"))


def test_nao_libera_mais_do_que_ha(caixa):
    reservar(caixa.tesoureira, caixa, "50.00")

    resposta = reservar(caixa.tesoureira, caixa, "80.00", operacao="liberar")

    assert resposta.status_code == 409


def test_nao_reserva_mais_do_que_o_livre(caixa):
    resposta = reservar(caixa.tesoureira, caixa, "1500.00")

    assert resposta.status_code == 409
    assert "livre" in resposta.json()["detail"]


def test_membro_nao_reserva_direto(caixa):
    """Membro pede dinheiro para o projeto do jeito de sempre: propondo."""
    assert reservar(caixa.membro, caixa, "10.00").status_code == 403


def test_projeto_encerrado_nao_recebe_reserva(caixa):
    caixa.dono.post(f"/projetos/{caixa.projeto_id}/cancelar")

    assert reservar(caixa.tesoureira, caixa, "10.00").status_code == 409


def test_historico_mostra_quem_e_por_que(caixa):
    reservar(caixa.tesoureira, caixa, "300.00", motivo="Parcela 1")
    reservar(caixa.dono, caixa, "50.00", operacao="liberar", motivo="Ajuste")

    historico = caixa.membro.get(f"/projetos/{caixa.projeto_id}/reservas").json()

    assert [(h["motivo"], Decimal(h["valor"])) for h in historico] == [
        ("Ajuste", Decimal("-50.00")),
        ("Parcela 1", Decimal("300.00")),
    ]


def test_cancelar_projeto_libera_o_reservado_do_caixa(caixa):
    reservar(caixa.tesoureira, caixa, "300.00")

    caixa.dono.post(f"/projetos/{caixa.projeto_id}/cancelar")

    conta = caixa.dono.get(f"/contas/{caixa.id}").json()
    assert Decimal(conta["reservado"]) == 0
    assert Decimal(conta["livre"]) == Decimal("1000")


def test_concluir_usa_o_que_foi_reservado_direto(caixa):
    """O excedente da compra continua medido contra o reservado."""
    caixa.dono.put(f"/contas/{caixa.id}", json={"ao_exceder_reservado": "bloqueia"})
    reservar(caixa.tesoureira, caixa, "500.00")

    acima = caixa.tesoureira.post(
        f"/projetos/{caixa.projeto_id}/concluir", json={"valor_efetivo": "600.00"}
    )
    dentro = caixa.tesoureira.post(
        f"/projetos/{caixa.projeto_id}/concluir", json={"valor_efetivo": "480.00"}
    )

    assert acima.status_code == 409
    assert dentro.status_code == 200


# --- limite: acima dele, vira votação ------------------------------------


def test_acima_do_limite_abre_votacao_em_vez_de_reservar(caixa):
    caixa.dono.put(f"/contas/{caixa.id}", json={"reserva_votacao_acima": "200.00"})

    resposta = reservar(caixa.tesoureira, caixa, "500.00", motivo="Comprar à vista")

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["reserva"] is None
    decisao = caixa.membro.get(f"/decisoes/{corpo['decisao_id']}").json()
    assert decisao["titulo"] == "Reservar R$ 500,00 para Geladeira"
    assert decisao["descricao"] == "Comprar à vista"
    assert [o["titulo"] for o in decisao["opcoes"]] == ["Reservar R$ 500,00", "Não reservar"]
    assert numeros(caixa)[0] == 0, "nada reservado antes da aprovação"


def test_ate_o_limite_continua_direto(caixa):
    caixa.dono.put(f"/contas/{caixa.id}", json={"reserva_votacao_acima": "200.00"})

    resposta = reservar(caixa.tesoureira, caixa, "200.00")

    assert resposta.json()["reserva"] is not None


def test_liberar_nunca_vira_votacao(caixa):
    reservar(caixa.tesoureira, caixa, "500.00")
    caixa.dono.put(f"/contas/{caixa.id}", json={"reserva_votacao_acima": "100.00"})

    resposta = reservar(caixa.tesoureira, caixa, "400.00", operacao="liberar")

    assert resposta.json()["reserva"] is not None


def test_aprovar_a_votacao_gera_a_reserva(caixa):
    caixa.dono.put(f"/contas/{caixa.id}", json={"reserva_votacao_acima": "200.00"})
    decisao_id = reservar(caixa.tesoureira, caixa, "500.00").json()["decisao_id"]
    decisao = caixa.dono.get(f"/decisoes/{decisao_id}").json()
    sim = decisao["opcoes"][0]["id"]

    for quem in (caixa.dono, caixa.tesoureira, caixa.membro):
        quem.post(f"/decisoes/{decisao_id}/votos", json={"preferencias": [sim]})
    caixa.dono.post(f"/decisoes/{decisao_id}/apurar")

    assert numeros(caixa)[0] == Decimal("500")
    (reserva,) = caixa.dono.get(f"/projetos/{caixa.projeto_id}/reservas").json()
    assert reserva["decisao_id"] == decisao_id
    assert reserva["feita_por"]["nome"] == "Tereza", "assina quem pediu o dinheiro"


def test_votacao_recusada_nao_reserva(caixa):
    caixa.dono.put(f"/contas/{caixa.id}", json={"reserva_votacao_acima": "200.00"})
    decisao_id = reservar(caixa.tesoureira, caixa, "500.00").json()["decisao_id"]
    nao = caixa.dono.get(f"/decisoes/{decisao_id}").json()["opcoes"][1]["id"]

    for quem in (caixa.dono, caixa.tesoureira, caixa.membro):
        quem.post(f"/decisoes/{decisao_id}/votos", json={"preferencias": [nao]})
    caixa.dono.post(f"/decisoes/{decisao_id}/apurar")

    assert numeros(caixa)[0] == 0


def test_conta_pessoal_nao_tem_limite_de_votacao(client, autenticado):
    pessoal = client.get("/contas/pessoal").json()

    resposta = client.put(f"/contas/{pessoal['id']}", json={"reserva_votacao_acima": "100.00"})

    assert resposta.status_code == 409


def test_dono_da_pessoal_reserva_direto(client, autenticado):
    pessoal = client.get("/contas/pessoal").json()
    client.post(
        "/transacoes/",
        json={"descricao": "Salario", "conta_id": pessoal["id"],
              "data_efetivacao": "2026-09-01T10:00:00Z", "valor": "500.00", "credito": True},
    )
    meta = client.post(f"/contas/{pessoal['id']}/projetos", json={"nome": "Bicicleta"}).json()

    resposta = client.post(f"/projetos/{meta['id']}/reservas", json={"valor": "120.00"})

    assert resposta.status_code == 201
    assert Decimal(client.get(f"/contas/{pessoal['id']}").json()["livre"]) == Decimal("380")
