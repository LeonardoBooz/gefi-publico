"""Quem pode movimentar dinheiro no caixa.

Dois eixos (ver docs/redesenho-caixas.md): o PAPEL da pessoa e a política
QUEM_LANCA do caixa. Com "tesouraria" (o padrão) só tesoureiro e
administrador lançam; com "todos", qualquer membro lança.
"""

import pytest


@pytest.fixture
def conta(client, autenticado):
    """Caixa com a política padrão: só a tesouraria lança."""
    return client.post(
        "/contas/", json={"nome": "Conta Empresa"}, headers=autenticado
    ).json()


@pytest.fixture
def conta_domestica(client, autenticado):
    """Todos lançam: a casa em que cada um registra o que gastou."""
    return client.post(
        "/contas/",
        json={"nome": "Conta Casa", "quem_lanca": "todos"},
        headers=autenticado,
    ).json()


@pytest.fixture
def colaborador(client, autenticado, conta, novo_usuario, navegador_de, por_dentro):
    """Membro comum, com dispositivo próprio (a sessão vive num cookie)."""
    usuario = novo_usuario("bruno@gefi.dev", nome="Bruno")
    vinculo = por_dentro(conta["id"], usuario.id)
    return vinculo, navegador_de(usuario.email)


def lancamento(conta_id, valor, credito):
    return {
        "descricao": "Lancamento",
        "conta_id": conta_id,
        "data_efetivacao": "2026-09-01T10:00:00Z",
        "valor": valor,
        "credito": credito,
    }


def papel(client, autenticado, conta, vinculo_id, novo):
    return client.put(
        f"/contas/{conta['id']}/membros/{vinculo_id}",
        json={"papel": novo},
        headers=autenticado,
    )


def test_quem_cria_administra(client, autenticado, conta):
    membros = client.get(f"/contas/{conta['id']}/membros", headers=autenticado).json()

    assert membros[0]["papel"] == "administrador"
    assert conta["quem_lanca"] == "tesouraria"
    assert conta["meu_papel"] == "administrador"
    assert conta["posso_lancar"] and conta["posso_gerir"] and conta["posso_movimentar"]


def test_membro_novo_entra_como_membro(colaborador):
    vinculo, _ = colaborador

    assert vinculo.papel == "membro"


@pytest.mark.parametrize("credito", [True, False])
def test_membro_nao_lanca_no_caixa_da_tesouraria(conta, colaborador, credito):
    _, bruno = colaborador

    resposta = bruno.post("/transacoes/", json=lancamento(conta["id"], "50.00", credito))

    assert resposta.status_code == 403
    assert "tesouraria" in resposta.json()["detail"]


def test_conta_lida_pelo_membro_diz_o_que_ele_pode(conta, colaborador):
    _, bruno = colaborador

    lida = bruno.get(f"/contas/{conta['id']}").json()

    assert lida["meu_papel"] == "membro"
    assert lida["posso_lancar"] is False
    assert lida["posso_gerir"] is False
    assert lida["posso_votar"] is True


def test_politica_todos_libera_qualquer_membro(
    conta_domestica, novo_usuario, navegador_de, por_dentro
):
    """Casa: o cônjuge entra como membro e já lança, sem promoção."""
    usuario = novo_usuario("maria@gefi.dev", nome="Maria")
    por_dentro(conta_domestica["id"], usuario.id)
    maria = navegador_de(usuario.email)

    credito = maria.post("/transacoes/", json=lancamento(conta_domestica["id"], "500.00", True))
    debito = maria.post("/transacoes/", json=lancamento(conta_domestica["id"], "50.00", False))

    assert credito.status_code == 201
    assert debito.status_code == 201
    assert maria.get(f"/contas/{conta_domestica['id']}").json()["posso_lancar"] is True


def test_politica_todos_nao_entrega_o_resto_da_tesouraria(
    conta_domestica, novo_usuario, navegador_de, por_dentro, client, autenticado
):
    """Lançar é uma coisa; mexer em projeto do grupo continua da tesouraria."""
    usuario = novo_usuario("maria@gefi.dev", nome="Maria")
    por_dentro(conta_domestica["id"], usuario.id)
    maria = navegador_de(usuario.email)
    projeto = client.post(
        f"/contas/{conta_domestica['id']}/projetos", json={"nome": "TV"}, headers=autenticado
    ).json()

    assert maria.post(f"/projetos/{projeto['id']}/cancelar").status_code == 403


def test_administrador_promove_a_tesoureiro(client, autenticado, conta, colaborador):
    vinculo, bruno = colaborador

    resposta = papel(client, autenticado, conta, vinculo.id, "tesoureiro")

    assert resposta.status_code == 200
    assert resposta.json()["papel"] == "tesoureiro"
    assert bruno.post("/transacoes/", json=lancamento(conta["id"], "500.00", True)).status_code == 201


def test_papel_pode_ser_retirado(client, autenticado, conta, colaborador):
    vinculo, bruno = colaborador
    papel(client, autenticado, conta, vinculo.id, "tesoureiro")

    papel(client, autenticado, conta, vinculo.id, "membro")

    assert bruno.post("/transacoes/", json=lancamento(conta["id"], "500.00", True)).status_code == 403


def test_membro_comum_nao_se_promove(conta, colaborador):
    vinculo, bruno = colaborador

    resposta = bruno.put(
        f"/contas/{conta['id']}/membros/{vinculo.id}", json={"papel": "administrador"}
    )

    assert resposta.status_code == 403


def test_papel_invalido_e_recusado(client, autenticado, conta, colaborador):
    vinculo, _ = colaborador

    assert papel(client, autenticado, conta, vinculo.id, "dono").status_code == 422


def test_caixa_nao_fica_sem_administrador(client, autenticado, conta):
    (unico,) = client.get(f"/contas/{conta['id']}/membros", headers=autenticado).json()

    resposta = papel(client, autenticado, conta, unico["id"], "tesoureiro")

    assert resposta.status_code == 409


def test_com_outro_administrador_o_primeiro_pode_descer(
    client, autenticado, conta, colaborador
):
    vinculo, _ = colaborador
    papel(client, autenticado, conta, vinculo.id, "administrador")
    eu = next(
        m for m in client.get(f"/contas/{conta['id']}/membros", headers=autenticado).json()
        if m["id"] != str(vinculo.id)
    )

    assert papel(client, autenticado, conta, eu["id"], "membro").status_code == 200


def test_admin_troca_a_politica(client, autenticado, conta, colaborador):
    _, bruno = colaborador

    resposta = client.put(
        f"/contas/{conta['id']}", json={"quem_lanca": "todos"}, headers=autenticado
    )

    assert resposta.status_code == 200
    assert bruno.post("/transacoes/", json=lancamento(conta["id"], "10.00", False)).status_code == 201


def test_membro_nao_edita_nem_apaga_lancamento_alheio(client, autenticado, conta, colaborador):
    """Brecha fechada na fase 2: antes bastava ser membro."""
    _, bruno = colaborador
    feito = client.post(
        "/transacoes/", json=lancamento(conta["id"], "100.00", True), headers=autenticado
    ).json()

    assert bruno.put(f"/transacoes/{feito['id']}", json={"descricao": "Mexi"}).status_code == 403
    assert bruno.delete(f"/transacoes/{feito['id']}").status_code == 403


def test_data_retorno_e_opcional(client, autenticado, conta):
    resposta = client.post(
        "/transacoes/", json=lancamento(conta["id"], "100.00", True), headers=autenticado
    )

    assert resposta.status_code == 201
    assert resposta.json()["data_retorno"] is None
