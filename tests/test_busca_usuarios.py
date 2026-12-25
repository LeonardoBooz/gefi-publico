"""Busca de pessoas por aproximação, com as travas de privacidade."""

import pytest

from src.orm.models import Usuario


def procurar(client, termo):
    return client.get("/usuarios/procurar", params={"termo": termo})


def apelidos_de(resposta):
    return [u["apelido"] for u in resposta.json()]


@pytest.fixture
def pessoas(novo_usuario):
    return {
        "joao": novo_usuario("joao@exemplo.com", nome="João", apelido="joao.silva"),
        "joana": novo_usuario("joana@exemplo.com", nome="Joana", apelido="jojo"),
        "pedro": novo_usuario("pedro@exemplo.com", nome="Pedro", apelido="pedrinho"),
    }


def test_acha_por_parte_do_nome_sem_acento(client, autenticado, pessoas):
    resposta = procurar(client, "joao")

    assert resposta.status_code == 200
    assert apelidos_de(resposta) == ["joao.silva"]


def test_acento_digitado_tambem_acha(client, autenticado, pessoas):
    assert apelidos_de(procurar(client, "JOÃO")) == ["joao.silva"]


def test_varias_palavras_em_qualquer_ordem(client, autenticado, pessoas):
    assert apelidos_de(procurar(client, "silva pedr")) == ["pedrinho"]


def test_apelido_que_comeca_com_o_termo_vem_primeiro(client, autenticado, pessoas):
    """"jo" acha João e Joana; quem tem o apelido começando por "jo" lidera."""
    assert apelidos_de(procurar(client, "jojo")) == ["jojo"]
    assert set(apelidos_de(procurar(client, "joa"))) == {"joao.silva", "jojo"}


def test_nunca_devolve_email(client, autenticado, pessoas):
    for pessoa in procurar(client, "silva").json():
        assert "email" not in pessoa


def test_no_maximo_cinco(client, autenticado, novo_usuario):
    for i in range(8):
        novo_usuario(f"clone{i}@exemplo.com", nome="Clone", apelido=f"clone{i}")

    assert len(procurar(client, "clone").json()) == 5


def test_minimo_de_tres_letras(client, autenticado, pessoas):
    assert procurar(client, "jo").status_code == 422


def test_email_so_completo(client, autenticado, pessoas):
    """Pedaço de e-mail não lista ninguém; endereço inteiro acha a pessoa."""
    assert procurar(client, "@exemplo.com").json() == []
    assert procurar(client, "exemplo.com").json() == []
    assert apelidos_de(procurar(client, "pedro@exemplo.com")) == ["pedrinho"]


def test_quem_desligou_nao_aparece(client, autenticado, pessoas, session):
    pedro = session.get(Usuario, pessoas["pedro"].id)
    pedro.pesquisavel = False
    session.commit()

    assert procurar(client, "pedro").json() == []
    # A busca exata continua: quem já sabe o apelido ainda convida.
    exata = client.get("/usuarios/buscar", params={"identificador": "@pedrinho"})
    assert exata.status_code == 200


def test_nao_confirmado_e_a_propria_pessoa_ficam_de_fora(
    client, autenticado, novo_usuario, usuario_confirmado, session
):
    pendente = session.get(
        Usuario, novo_usuario("pend@exemplo.com", nome="Pendente", apelido="pendente").id
    )
    pendente.email_verificado = False
    session.commit()

    assert procurar(client, "pendente").json() == []
    assert procurar(client, usuario_confirmado.apelido).json() == []


def test_curinga_digitado_e_literal(client, autenticado, pessoas):
    assert procurar(client, "%%%").json() == []
    assert procurar(client, "j_o").json() == []


def test_busca_acompanha_a_troca_de_nome(client, autenticado, pessoas, session):
    joana = session.get(Usuario, pessoas["joana"].id)
    joana.nome = "Mariana"
    session.commit()

    assert apelidos_de(procurar(client, "mariana")) == ["jojo"]
    assert "jojo" not in apelidos_de(procurar(client, "joana"))


def test_desligar_pelo_perfil(client, autenticado, usuario_confirmado):
    resposta = client.put(
        f"/usuarios/{usuario_confirmado.id}", json={"pesquisavel": False}
    )

    assert resposta.status_code == 200
    assert resposta.json()["pesquisavel"] is False


def test_exige_login(crua):
    assert crua.get("/usuarios/procurar", params={"termo": "joao"}).status_code == 401
