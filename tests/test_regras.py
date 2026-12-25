"""Os eixos da regra atravessando o fluxo HTTP.

Regra de decisão ainda não tem endpoint — é criada direto no banco. Vale
como lacuna conhecida: hoje só dá para configurar uma conta via SQL.
"""

import pytest

from src.security import hash_senha

FUTURO = "2027-01-01T00:00:00Z"


@pytest.fixture
def cria_regra(session):
    from src.orm.models import RegraDecisao

    def fabricar(**campos):
        regra = RegraDecisao(descricao=campos.pop("descricao", "regra"), **campos)
        session.add(regra)
        session.commit()
        session.refresh(regra)
        return regra

    return fabricar


@pytest.fixture
def conta(client, autenticado):
    return client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()


@pytest.fixture
def eleitores(client, autenticado, conta, novo_usuario, navegador_de, por_dentro):
    """Devolve N eleitores (membros comuns), cada um no seu dispositivo.

    O primeiro é o próprio criador da conta (o `client` já logado); os
    demais ganham cliente próprio, porque a sessão vive num cookie e dois
    logins no mesmo cliente derrubariam um ao outro.
    """

    def fabricar(quantidade):
        votantes = [client]
        for indice in range(quantidade - 1):
            usuario = novo_usuario(f"eleitor{indice}@gefi.dev", nome="Eleitor")
            por_dentro(conta["id"], usuario.id)
            votantes.append(navegador_de(usuario.email))
        return votantes

    return fabricar


def propor(client, cabecalho, conta_id, regra_id=None):
    corpo = {
        "titulo": "O que compramos?",
        "data_limite": FUTURO,
        "opcoes": [{"titulo": "A"}, {"titulo": "B"}, {"titulo": "C"}],
    }
    if regra_id is not None:
        corpo["regra_id"] = str(regra_id)
    return client.post(
        f"/contas/{conta_id}/decisoes", json=corpo, headers=cabecalho
    ).json()


def votar(votante, decisao, ordem):
    """`ordem` são letras: 'AC' = A em 1º, C em 2º."""
    por_titulo = {o["titulo"]: o["id"] for o in decisao["opcoes"]}
    return votante.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [por_titulo[letra] for letra in ordem]},
    )


def titulo_da(decisao, opcao_id):
    return next(o["titulo"] for o in decisao["opcoes"] if o["id"] == opcao_id)


# As mesmas cédulas dão vencedores diferentes conforme o método:
# primeira escolha empata A e B, eliminação elege A, Borda elege C.
CEDULAS = ["AC", "AC", "BC", "BC", "CA"]


def apurar_com(client, cabecalho, conta, cria_regra, eleitores, metodo):
    regra = cria_regra(metodo_apuracao=metodo)
    votantes = eleitores(len(CEDULAS))
    decisao = propor(client, cabecalho, conta["id"], regra.id)
    for votante, ordem in zip(votantes, CEDULAS):
        votar(votante, decisao, ordem)
    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=cabecalho
    ).json()
    return decisao, resultado


def test_primeira_escolha_empata_e_nao_fecha(
    client, autenticado, conta, cria_regra, eleitores
):
    decisao, resultado = apurar_com(
        client, autenticado, conta, cria_regra, eleitores, "primeira_escolha"
    )

    assert resultado["metodo"] == "primeira_escolha"
    assert resultado["vencedora"] is None
    assert len(resultado["empatadas"]) == 2
    atual = client.get(f"/decisoes/{decisao['id']}", headers=autenticado).json()
    assert atual["situacao"] == "aberta"


def test_eliminacao_sucessiva_elege_a(
    client, autenticado, conta, cria_regra, eleitores
):
    """C é eliminada e seu voto migra para A, que fecha maioria."""
    decisao, resultado = apurar_com(
        client, autenticado, conta, cria_regra, eleitores, "eliminacao_sucessiva"
    )

    assert titulo_da(decisao, resultado["vencedora"]) == "A"
    assert resultado["observacao"] == "aprovada"


def test_borda_elege_c_com_as_mesmas_cedulas(
    client, autenticado, conta, cria_regra, eleitores
):
    """C nunca lidera, mas é a segunda opção de quase todos."""
    decisao, resultado = apurar_com(
        client, autenticado, conta, cria_regra, eleitores, "borda"
    )

    assert titulo_da(decisao, resultado["vencedora"]) == "C"


def test_condorcet_elege_quem_ganha_de_todas(
    client, autenticado, conta, cria_regra, eleitores
):
    decisao, resultado = apurar_com(
        client, autenticado, conta, cria_regra, eleitores, "condorcet"
    )

    assert titulo_da(decisao, resultado["vencedora"]) == "C"
    assert "Condorcet" in resultado["observacao"] or resultado["observacao"] == (
        "aprovada"
    )


# --- eixos de elegibilidade e validação --------------------------------


def test_quem_vota_todos_inclui_membro_comum(
    client, autenticado, conta, cria_regra, novo_usuario, navegador_de,
    por_dentro,
):
    regra = cria_regra(quem_vota="todos", tipo="qualquer_um")
    usuario = novo_usuario("obs@gefi.dev", nome="Observador")
    por_dentro(conta["id"], usuario.id)
    observador = navegador_de(usuario.email)

    decisao = propor(client, autenticado, conta["id"], regra.id)
    resposta = votar(observador, decisao, "A")

    assert resposta.status_code == 200


def test_quem_vota_administradores_exclui_os_outros(
    client, autenticado, conta, cria_regra, novo_usuario, navegador_de,
    por_dentro,
):
    regra = cria_regra(quem_vota="administradores", tipo="qualquer_um")
    usuario = novo_usuario("tes@gefi.dev", nome="Tesoureira")
    por_dentro(conta["id"], usuario.id, papel="tesoureiro")
    tesoureira = navegador_de(usuario.email)

    decisao = propor(client, autenticado, conta["id"], regra.id)

    assert votar(tesoureira, decisao, "A").status_code == 403
    assert votar(client, decisao, "A").status_code == 200


def test_unanimidade_bloqueia_com_divergencia(
    client, autenticado, conta, cria_regra, eleitores
):
    """Dois de três querem A: há vencedora, mas não há acordo."""
    regra = cria_regra(tipo="unanimidade")
    votantes = eleitores(3)
    decisao = propor(client, autenticado, conta["id"], regra.id)
    votar(votantes[0], decisao, "A")
    votar(votantes[1], decisao, "A")
    votar(votantes[2], decisao, "B")

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert resultado["vencedora"] is not None
    assert "unanimidade" in resultado["observacao"]


def test_unanimidade_bloqueia_com_ausente(
    client, autenticado, conta, cria_regra, eleitores
):
    """Unanimidade exige que todos votem, não só que os presentes concordem."""
    regra = cria_regra(tipo="unanimidade")
    votantes = eleitores(3)
    decisao = propor(client, autenticado, conta["id"], regra.id)
    votar(votantes[0], decisao, "A")
    votar(votantes[1], decisao, "A")

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert "faltam votar" in resultado["observacao"]


def test_unanimidade_aprova_com_acordo(
    client, autenticado, conta, cria_regra, eleitores
):
    regra = cria_regra(tipo="unanimidade")
    votantes = eleitores(2)
    decisao = propor(client, autenticado, conta["id"], regra.id)
    for votante in votantes:
        votar(votante, decisao, "AB")

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert resultado["observacao"] == "aprovada"


def test_quorum_minimo_bloqueia_e_libera(
    client, autenticado, conta, cria_regra, eleitores
):
    regra = cria_regra(tipo="quorum_minimo", quorum_minimo=3)
    votantes = eleitores(4)
    decisao = propor(client, autenticado, conta["id"], regra.id)

    votar(votantes[0], decisao, "A")
    votar(votantes[1], decisao, "A")
    parcial = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()
    assert "quórum" in parcial["observacao"]

    votar(votantes[2], decisao, "A")
    completo = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()
    assert completo["observacao"] == "aprovada"


# --- voto anônimo -------------------------------------------------------


def test_voto_anonimo_esconde_a_escolha_mas_mostra_quem_votou(
    client, autenticado, conta, cria_regra, eleitores
):
    regra = cria_regra(voto_anonimo=True, tipo="qualquer_um")
    votantes = eleitores(2)
    decisao = propor(client, autenticado, conta["id"], regra.id)
    votar(votantes[0], decisao, "A")
    votar(votantes[1], decisao, "B")

    votos = client.get(f"/decisoes/{decisao['id']}/votos", headers=autenticado).json()

    assert len(votos) == 2
    assert all(v["preferencias"] == [] for v in votos)
    assert len({v["membro_id"] for v in votos}) == 2


def test_decisao_anonima_se_identifica_como_tal(
    client, autenticado, conta, cria_regra
):
    regra = cria_regra(voto_anonimo=True)

    decisao = propor(client, autenticado, conta["id"], regra.id)

    assert decisao["voto_anonimo"] is True


def test_votacao_aberta_mostra_a_escolha(
    client, autenticado, conta, cria_regra, eleitores
):
    regra = cria_regra(voto_anonimo=False, tipo="qualquer_um")
    votantes = eleitores(1)
    decisao = propor(client, autenticado, conta["id"], regra.id)
    votar(votantes[0], decisao, "A")

    votos = client.get(f"/decisoes/{decisao['id']}/votos", headers=autenticado).json()

    assert len(votos[0]["preferencias"]) == 1


def test_anonimato_nao_impede_apuracao(
    client, autenticado, conta, cria_regra, eleitores
):
    """O vínculo some da API, mas continua no banco — é ele que apura."""
    regra = cria_regra(voto_anonimo=True, tipo="qualquer_um")
    votantes = eleitores(3)
    decisao = propor(client, autenticado, conta["id"], regra.id)
    votar(votantes[0], decisao, "A")
    votar(votantes[1], decisao, "A")
    votar(votantes[2], decisao, "B")

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert titulo_da(decisao, resultado["vencedora"]) == "A"
    assert resultado["votantes"] == 3


def test_anonimato_ainda_impede_voto_duplicado(
    client, autenticado, conta, cria_regra, eleitores
):
    regra = cria_regra(voto_anonimo=True, tipo="qualquer_um")
    votantes = eleitores(1)
    decisao = propor(client, autenticado, conta["id"], regra.id)

    votar(votantes[0], decisao, "A")
    votar(votantes[0], decisao, "B")

    votos = client.get(f"/decisoes/{decisao['id']}/votos", headers=autenticado).json()
    assert len(votos) == 1
