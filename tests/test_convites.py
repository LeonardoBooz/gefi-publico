"""Convites: entrar numa conta deixa de ser algo que acontece COM alguém."""

import pytest


@pytest.fixture
def conta(client, autenticado):
    resposta = client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    )
    assert resposta.status_code == 201
    return resposta.json()


@pytest.fixture
def convidado(novo_usuario, navegador_de):
    usuario = novo_usuario("bruno@gefi.dev", nome="Bruno")
    return usuario, navegador_de(usuario.email)


def convidar(client, autenticado, conta, usuario, **extra):
    return client.post(
        f"/contas/{conta['id']}/convites",
        json={"convidado": str(usuario.id), **extra},
        headers=autenticado,
    )


# --- o convite não cria vínculo ------------------------------------------


def test_convite_nao_da_acesso_antes_do_aceite(
    client, autenticado, conta, convidado
):
    """O ponto todo da mudança.

    Enquanto não aceita, a pessoa não vê a conta — nem sabe que ela existe,
    porque a porta de autorização responde 404 a quem não é membro.
    """
    usuario, navegador = convidado

    assert convidar(client, autenticado, conta, usuario).status_code == 201

    membros = client.get(
        f"/contas/{conta['id']}/membros", headers=autenticado
    ).json()
    assert len(membros) == 1, "ninguém entrou ainda"
    assert navegador.get(f"/contas/{conta['id']}").status_code == 404
    assert navegador.get("/contas/").json() == []


def test_aceitar_cria_o_vinculo_com_os_papeis_propostos(
    client, autenticado, conta, convidado
):
    usuario, navegador = convidado
    convite = convidar(client, autenticado, conta, usuario, papel="tesoureiro").json()

    aceite = navegador.post(f"/convites/{convite['id']}/aceitar")

    assert aceite.status_code == 201
    assert aceite.json()["papel"] == "tesoureiro"
    assert navegador.get(f"/contas/{conta['id']}").status_code == 200


def test_recusar_nao_cria_vinculo(client, autenticado, conta, convidado):
    usuario, navegador = convidado
    convite = convidar(client, autenticado, conta, usuario).json()

    assert navegador.post(f"/convites/{convite['id']}/recusar").status_code == 204
    assert navegador.get(f"/contas/{conta['id']}").status_code == 404


def test_convite_aparece_para_quem_recebeu(
    client, autenticado, conta, convidado
):
    usuario, navegador = convidado
    convidar(client, autenticado, conta, usuario, mensagem="Entra aí")

    recebidos = navegador.get("/convites").json()

    assert len(recebidos) == 1
    assert recebidos[0]["conta_nome"] == "Conta Casa"
    assert recebidos[0]["mensagem"] == "Entra aí"
    assert recebidos[0]["de"]["nome"] == "Ana"


def test_convite_nao_entrega_o_email_de_ninguem(
    client, autenticado, conta, convidado
):
    usuario, navegador = convidado
    convidar(client, autenticado, conta, usuario)

    (recebido,) = navegador.get("/convites").json()

    assert "email" not in recebido["de"]
    assert "email" not in recebido["para"]
    assert recebido["de"]["apelido"]


# --- quem pode o quê ------------------------------------------------------


def test_so_quem_foi_convidado_responde(
    client, autenticado, conta, convidado, novo_usuario, navegador_de
):
    """404 e não 403: nem se confirma que aquele convite existe."""
    usuario, _ = convidado
    convite = convidar(client, autenticado, conta, usuario).json()
    intruso = novo_usuario("intruso@gefi.dev", nome="Intruso")
    dele = navegador_de(intruso.email)

    assert dele.post(f"/convites/{convite['id']}/aceitar").status_code == 404
    assert dele.post(f"/convites/{convite['id']}/recusar").status_code == 404


def test_nao_responde_duas_vezes(client, autenticado, conta, convidado):
    usuario, navegador = convidado
    convite = convidar(client, autenticado, conta, usuario).json()
    navegador.post(f"/convites/{convite['id']}/aceitar")

    de_novo = navegador.post(f"/convites/{convite['id']}/recusar")

    assert de_novo.status_code == 409


def test_reenviar_atualiza_em_vez_de_empilhar(
    client, autenticado, conta, convidado
):
    usuario, navegador = convidado
    primeiro = convidar(client, autenticado, conta, usuario).json()

    segundo = convidar(client, autenticado, conta, usuario, papel="administrador").json()

    assert primeiro["papel"] == "membro", "o padrão do convite é membro"
    assert segundo["id"] == primeiro["id"]
    assert segundo["papel"] == "administrador"
    assert len(navegador.get("/convites").json()) == 1


def test_cancelar_retira_o_convite(client, autenticado, conta, convidado):
    usuario, navegador = convidado
    convite = convidar(client, autenticado, conta, usuario).json()

    cancelado = client.delete(
        f"/contas/{conta['id']}/convites/{convite['id']}", headers=autenticado
    )

    assert cancelado.status_code == 204
    assert navegador.get("/convites").json() == []
    assert navegador.post(f"/convites/{convite['id']}/aceitar").status_code == 409


def test_nao_convida_quem_ja_e_membro(
    client, autenticado, conta, convidado
):
    usuario, navegador = convidado
    convite = convidar(client, autenticado, conta, usuario).json()
    navegador.post(f"/convites/{convite['id']}/aceitar")

    assert convidar(client, autenticado, conta, usuario).status_code == 409


def test_nao_convida_quem_nao_confirmou_o_email(
    client, autenticado, conta, session
):
    """Mesma trava de antes, agora no convite."""
    from src.orm.models import Usuario
    from src.security import hash_senha

    pendente = Usuario(
        nome="Pendente",
        ultimo_nome="Silva",
        email="pendente@gefi.dev",
        apelido="pendente.silva",
        senha=hash_senha("senhaforte123"),
        email_verificado=False,
    )
    session.add(pendente)
    session.commit()
    session.refresh(pendente)

    resposta = convidar(client, autenticado, conta, pendente)

    assert resposta.status_code == 409
    assert "confirm" in resposta.json()["detail"].lower()
