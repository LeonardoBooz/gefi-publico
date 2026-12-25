"""Projetos: reserva, conclusão e o invariante do saldo livre."""

from decimal import Decimal

import pytest


@pytest.fixture
def conta(client, autenticado):
    return client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()


def creditar(client, cabecalho, conta_id, valor):
    return client.post(
        "/transacoes/",
        json={
            "descricao": "Aporte",
            "conta_id": conta_id,
            "data_efetivacao": "2026-09-01T10:00:00Z",
            "valor": valor,
            "credito": True,
        },
        headers=cabecalho,
    )


def saldos(client, cabecalho, conta_id):
    corpo = client.get(f"/contas/{conta_id}", headers=cabecalho).json()
    return (
        Decimal(corpo["saldo"]),
        Decimal(corpo["reservado"]),
        Decimal(corpo["livre"]),
    )


def reservar(client, cabecalho, conta_id, projeto_id, valor, titulo="Destinar"):
    """Decisão de uma opção só, aprovada — o caminho curto até a reserva."""
    decisao = client.post(
        f"/contas/{conta_id}/decisoes",
        json={
            "titulo": titulo,
            "data_limite": "2027-01-01T00:00:00Z",
            "opcoes": [
                {"titulo": titulo, "projeto_id": projeto_id, "valor": valor},
                {"titulo": f"{titulo} - nao"},
            ],
        },
        headers=cabecalho,
    ).json()
    alvo = next(o for o in decisao["opcoes"] if o["projeto_id"] == projeto_id)
    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [alvo["id"]]},
        headers=cabecalho,
    )
    return client.post(f"/decisoes/{decisao['id']}/apurar", headers=cabecalho).json()


@pytest.fixture
def projeto(client, autenticado, conta):
    creditar(client, autenticado, conta["id"], "1000.00")
    return client.post(
        f"/contas/{conta['id']}/projetos",
        json={"nome": "Lava loucas", "valor_alvo": "800.00"},
        headers=autenticado,
    ).json()


def test_conta_nova_tem_os_tres_saldos_zerados(client, autenticado, conta):
    assert saldos(client, autenticado, conta["id"]) == (0, 0, 0)


def test_credito_vai_todo_para_o_livre(client, autenticado, conta):
    creditar(client, autenticado, conta["id"], "1000.00")

    saldo, reservado, livre = saldos(client, autenticado, conta["id"])

    assert (saldo, reservado, livre) == (1000, 0, 1000)


def test_decisao_aprovada_reserva_e_tira_do_livre(
    client, autenticado, conta, projeto
):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")

    saldo, reservado, livre = saldos(client, autenticado, conta["id"])

    assert (saldo, reservado, livre) == (1000, 200, 800)


def test_livre_nao_se_mexe_ao_concluir_pelo_valor_reservado(
    client, autenticado, conta, projeto
):
    """O invariante: concluir troca 'reservado' por 'gasto', sem mexer no livre.

    Se o livre pulasse aqui, a reserva não estaria significando nada.
    """
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    _, _, livre_antes = saldos(client, autenticado, conta["id"])

    client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"valor_efetivo": "200.00"},
        headers=autenticado,
    )

    saldo, reservado, livre = saldos(client, autenticado, conta["id"])
    assert livre == livre_antes == 800
    assert (saldo, reservado) == (800, 0)


def test_comprar_por_menos_devolve_a_sobra(client, autenticado, conta, projeto):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")

    client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"valor_efetivo": "150.00"},
        headers=autenticado,
    )

    saldo, reservado, livre = saldos(client, autenticado, conta["id"])
    assert (saldo, reservado, livre) == (850, 0, 850)


def test_comprar_por_mais_puxa_do_livre(client, autenticado, conta, projeto):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")

    resposta = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"valor_efetivo": "250.00"},
        headers=autenticado,
    )

    assert resposta.status_code == 200
    saldo, reservado, livre = saldos(client, autenticado, conta["id"])
    assert (saldo, reservado, livre) == (750, 0, 750)


def test_cancelar_libera_a_reserva_sem_gerar_despesa(
    client, autenticado, conta, projeto
):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")

    client.post(f"/projetos/{projeto['id']}/cancelar", headers=autenticado)

    saldo, reservado, livre = saldos(client, autenticado, conta["id"])
    assert (saldo, reservado, livre) == (1000, 0, 1000)


def test_conclusao_gera_transacao_com_origem_projeto(
    client, autenticado, conta, projeto
):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")

    concluido = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"valor_efetivo": "200.00"},
        headers=autenticado,
    ).json()

    transacao = client.get(
        f"/transacoes/{concluido['transacao_id']}", headers=autenticado
    ).json()
    assert transacao["origem"] == "projeto"
    assert transacao["credito"] is False


def test_nao_conclui_projeto_duas_vezes(client, autenticado, conta, projeto):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"valor_efetivo": "200.00"},
        headers=autenticado,
    )

    repetida = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"valor_efetivo": "200.00"},
        headers=autenticado,
    )

    assert repetida.status_code == 409


def test_concluir_exige_valor_ou_transacao_e_nao_os_dois(
    client, autenticado, projeto
):
    nenhum = client.post(
        f"/projetos/{projeto['id']}/concluir", json={}, headers=autenticado
    )

    assert nenhum.status_code == 422


# --- anexar transação já lançada (o caminho da importação) --------------


def debitar(client, cabecalho, conta_id, valor, descricao="Compra"):
    return client.post(
        "/transacoes/",
        json={
            "descricao": descricao,
            "conta_id": conta_id,
            "data_efetivacao": "2026-09-05T10:00:00Z",
            "valor": valor,
            "credito": False,
        },
        headers=cabecalho,
    ).json()


def test_anexar_nao_cria_transacao_nova(client, autenticado, conta, projeto):
    """O débito já está no extrato; concluir só libera a reserva."""
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    compra = debitar(client, autenticado, conta["id"], "200.00")
    antes = len(client.get("/transacoes/", headers=autenticado).json())

    concluido = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"transacao_id": compra["id"]},
        headers=autenticado,
    ).json()

    depois = client.get("/transacoes/", headers=autenticado).json()
    assert len(depois) == antes
    assert concluido["transacao_id"] == compra["id"]
    assert Decimal(concluido["valor_efetivo"]) == 200


def test_anexar_fecha_o_ciclo_com_o_livre_correto(
    client, autenticado, conta, projeto
):
    """1000 - 200 gastos = 800 livre, com a reserva liberada no fim."""
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    compra = debitar(client, autenticado, conta["id"], "200.00")
    assert saldos(client, autenticado, conta["id"]) == (800, 200, 600)

    client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"transacao_id": compra["id"]},
        headers=autenticado,
    )

    assert saldos(client, autenticado, conta["id"]) == (800, 0, 800)


def test_anexa_transacao_importada(client, session, autenticado, conta, projeto):
    """Transação vinda do extrato segue o mesmo caminho da manual."""
    from src.orm.models import Transacao

    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    compra = debitar(client, autenticado, conta["id"], "180.00")
    importada = session.get(Transacao, compra["id"])
    importada.origem = "importada"
    importada.identificador_externo = "digital-de-teste"
    session.commit()

    concluido = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"transacao_id": compra["id"]},
        headers=autenticado,
    )

    assert concluido.status_code == 200
    assert Decimal(concluido.json()["valor_efetivo"]) == 180


def test_nao_anexa_credito(client, autenticado, conta, projeto):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    aporte = creditar(client, autenticado, conta["id"], "200.00").json()

    resposta = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"transacao_id": aporte["id"]},
        headers=autenticado,
    )

    assert resposta.status_code == 409
    assert "débito" in resposta.json()["detail"]


def test_nao_anexa_transacao_de_outra_conta(client, autenticado, conta, projeto):
    outra = client.post(
        "/contas/", json={"nome": "Outra Conta"}, headers=autenticado
    ).json()
    creditar(client, autenticado, outra["id"], "500.00")
    de_fora = debitar(client, autenticado, outra["id"], "100.00")

    resposta = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"transacao_id": de_fora["id"]},
        headers=autenticado,
    )

    assert resposta.status_code == 409
    assert "outra conta" in resposta.json()["detail"]


def test_mesma_transacao_nao_serve_a_dois_projetos(
    client, autenticado, conta, projeto
):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    compra = debitar(client, autenticado, conta["id"], "200.00")
    client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"transacao_id": compra["id"]},
        headers=autenticado,
    )
    segundo = client.post(
        f"/contas/{conta['id']}/projetos",
        json={"nome": "Cadeira"},
        headers=autenticado,
    ).json()

    resposta = client.post(
        f"/projetos/{segundo['id']}/concluir",
        json={"transacao_id": compra["id"]},
        headers=autenticado,
    )

    assert resposta.status_code == 409
    assert "já é a despesa" in resposta.json()["detail"]


def test_valor_e_transacao_juntos_sao_conflito(client, autenticado, conta, projeto):
    reservar(client, autenticado, conta["id"], projeto["id"], "200.00")
    compra = debitar(client, autenticado, conta["id"], "200.00")

    resposta = client.post(
        f"/projetos/{projeto['id']}/concluir",
        json={"valor_efetivo": "200.00", "transacao_id": compra["id"]},
        headers=autenticado,
    )

    assert resposta.status_code == 422
