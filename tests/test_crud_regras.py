"""CRUD de regras de decisão e o isolamento entre contas."""

import pytest

from src.security import hash_senha
from src.service.regras import semear_predefinidas


@pytest.fixture(autouse=True)
def predefinidas(session):
    """As predefinições nascem no startup, que o TestClient não dispara."""
    semear_predefinidas(session)


@pytest.fixture
def conta(client, autenticado):
    return client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()


@pytest.fixture
def outra_dona(novo_usuario, navegador_de):
    """Usuária com conta própria, no seu dispositivo, para o isolamento."""
    usuario = novo_usuario("bia@gefi.dev", nome="Bia")
    navegador = navegador_de(usuario.email)
    conta = navegador.post("/contas/", json={"nome": "Conta Bia"}).json()
    return navegador, conta


NOVA = {
    "descricao": "Unanimidade anonima",
    "quem_vota": "todos",
    "metodo_apuracao": "condorcet",
    "tipo": "unanimidade",
    "voto_anonimo": True,
}


def test_predefinidas_ficam_disponiveis(client, autenticado):
    resposta = client.get("/regras/predefinidas", headers=autenticado)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert len(corpo) >= 5
    assert all(r["predefinida"] is True for r in corpo)
    assert all(r["conta_id"] is None for r in corpo)


def test_semear_e_idempotente(session):
    antes = len(semear_predefinidas.__doc__ or "")  # só para manter o import

    assert semear_predefinidas(session) == 0
    assert antes >= 0


def test_criar_regra_na_conta(client, autenticado, conta):
    resposta = client.post(
        f"/contas/{conta['id']}/regras", json=NOVA, headers=autenticado
    )

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["conta_id"] == conta["id"]
    assert corpo["predefinida"] is False
    assert corpo["metodo_apuracao"] == "condorcet"


def test_listar_da_conta_traz_proprias_e_predefinidas(client, autenticado, conta):
    client.post(f"/contas/{conta['id']}/regras", json=NOVA, headers=autenticado)

    corpo = client.get(f"/contas/{conta['id']}/regras", headers=autenticado).json()

    assert any(r["predefinida"] for r in corpo)
    assert any(r["descricao"] == NOVA["descricao"] for r in corpo)


def test_metodo_invalido_e_recusado(client, autenticado, conta):
    resposta = client.post(
        f"/contas/{conta['id']}/regras",
        json={**NOVA, "metodo_apuracao": "sorteio"},
        headers=autenticado,
    )

    assert resposta.status_code == 422


def test_quorum_minimo_exige_o_numero(client, autenticado, conta):
    resposta = client.post(
        f"/contas/{conta['id']}/regras",
        json={"descricao": "Com quorum", "tipo": "quorum_minimo"},
        headers=autenticado,
    )

    assert resposta.status_code == 422


def test_atualizar_regra_propria(client, autenticado, conta):
    regra = client.post(
        f"/contas/{conta['id']}/regras", json=NOVA, headers=autenticado
    ).json()

    resposta = client.put(
        f"/regras/{regra['id']}",
        json={"metodo_apuracao": "borda", "voto_anonimo": False},
        headers=autenticado,
    )

    assert resposta.status_code == 200
    assert resposta.json()["metodo_apuracao"] == "borda"
    assert resposta.json()["voto_anonimo"] is False


def test_predefinida_nao_pode_ser_alterada(client, autenticado):
    predefinida = client.get("/regras/predefinidas", headers=autenticado).json()[0]

    resposta = client.put(
        f"/regras/{predefinida['id']}",
        json={"descricao": "Sequestrada"},
        headers=autenticado,
    )

    assert resposta.status_code == 403


def test_predefinida_nao_pode_ser_removida(client, autenticado):
    predefinida = client.get("/regras/predefinidas", headers=autenticado).json()[0]

    resposta = client.delete(f"/regras/{predefinida['id']}", headers=autenticado)

    assert resposta.status_code == 403


def test_remover_regra_propria(client, autenticado, conta):
    regra = client.post(
        f"/contas/{conta['id']}/regras", json=NOVA, headers=autenticado
    ).json()

    assert client.delete(f"/regras/{regra['id']}", headers=autenticado).status_code == 204
    assert client.get(f"/regras/{regra['id']}", headers=autenticado).status_code == 404


def test_regra_em_uso_nao_e_removida(client, autenticado, conta):
    regra = client.post(
        f"/contas/{conta['id']}/regras", json=NOVA, headers=autenticado
    ).json()
    client.put(
        f"/contas/{conta['id']}",
        json={"regras_decisao_id": regra["id"]},
        headers=autenticado,
    )

    resposta = client.delete(f"/regras/{regra['id']}", headers=autenticado)

    assert resposta.status_code == 409


# --- isolamento entre contas -------------------------------------------


def test_regra_de_outra_conta_nao_e_visivel(client, autenticado, conta, outra_dona):
    bia, conta_bia = outra_dona
    da_bia = bia.post(
        f"/contas/{conta_bia['id']}/regras", json=NOVA
    ).json()

    resposta = client.get(f"/regras/{da_bia['id']}", headers=autenticado)

    assert resposta.status_code == 404


def test_nao_da_para_apontar_regra_de_outra_conta(
    client, autenticado, conta, outra_dona
):
    """Sem isto, um terceiro mudaria como esta conta decide."""
    bia, conta_bia = outra_dona
    da_bia = bia.post(
        f"/contas/{conta_bia['id']}/regras", json=NOVA
    ).json()

    resposta = client.put(
        f"/contas/{conta['id']}",
        json={"regras_decisao_id": da_bia["id"]},
        headers=autenticado,
    )

    assert resposta.status_code == 404


def test_decisao_nao_aponta_regra_de_outra_conta(
    client, autenticado, conta, outra_dona
):
    bia, conta_bia = outra_dona
    da_bia = bia.post(
        f"/contas/{conta_bia['id']}/regras", json=NOVA
    ).json()

    resposta = client.post(
        f"/contas/{conta['id']}/decisoes",
        json={
            "titulo": "Tentativa",
            "data_limite": "2027-01-01T00:00:00Z",
            "regra_id": da_bia["id"],
            "opcoes": [{"titulo": "A"}, {"titulo": "B"}],
        },
        headers=autenticado,
    )

    assert resposta.status_code == 404


def test_membro_comum_nao_cria_regra(
    client, autenticado, conta, novo_usuario, navegador_de, por_dentro
):
    usuario = novo_usuario("comum@gefi.dev", nome="Comum")
    por_dentro(conta["id"], usuario.id)

    resposta = navegador_de(usuario.email).post(
        f"/contas/{conta['id']}/regras", json=NOVA
    )

    assert resposta.status_code == 403


def test_conta_criada_com_predefinida(client, autenticado):
    predefinida = client.get("/regras/predefinidas", headers=autenticado).json()[0]

    conta = client.post(
        "/contas/",
        json={"nome": "Conta Regrada", "regras_decisao_id": predefinida["id"]},
        headers=autenticado,
    )

    assert conta.status_code == 201
    assert conta.json()["regras_decisao_id"] == predefinida["id"]
