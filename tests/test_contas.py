"""Contas, membros e as regras de acesso entre usuários."""

import pytest

@pytest.fixture
def outro(novo_usuario, navegador_de):
    """Segundo usuário, no seu próprio dispositivo.

    Cliente separado porque a sessão agora vive num cookie: dois logins no
    mesmo cliente derrubariam um ao outro, como num navegador de verdade.
    """
    usuario = novo_usuario("bruno@gefi.dev", nome="Bruno")
    return usuario, navegador_de(usuario.email)


@pytest.fixture
def conta(client, autenticado):
    resposta = client.post("/contas/", json={"nome": "Conta Casa"}, headers=autenticado)
    assert resposta.status_code == 201
    return resposta.json()


def test_criador_vira_administrador(client, autenticado, conta):
    membros = client.get(f"/contas/{conta['id']}/membros", headers=autenticado).json()

    assert len(membros) == 1
    assert membros[0]["papel"] == "administrador"


def test_criador_vem_do_token_e_nao_do_corpo(client, autenticado, usuario_confirmado):
    resposta = client.post(
        "/contas/",
        json={"nome": "Outra", "criador": "00000000-0000-0000-0000-000000000000"},
        headers=autenticado,
    )

    assert resposta.status_code == 201
    assert resposta.json()["criador"] == str(usuario_confirmado.id)


def test_conta_nova_comeca_zerada(conta):
    assert float(conta["saldo"]) == 0


def test_listar_traz_so_as_contas_do_usuario(client, autenticado, conta, outro):
    _, navegador_outro = outro

    assert len(client.get("/contas/", headers=autenticado).json()) == 1
    assert navegador_outro.get("/contas/").json() == []


def test_nao_membro_recebe_404_e_nao_403(client, conta, outro):
    """404 de propósito: 403 confirmaria que a conta existe."""
    _, navegador = outro

    assert navegador.get(f"/contas/{conta['id']}").status_code == 404
    assert (
        navegador.put(
            f"/contas/{conta['id']}", json={"nome": "Roubada"}
        ).status_code
        == 404
    )
    assert navegador.delete(f"/contas/{conta['id']}").status_code == 404


def test_membro_comum_nao_altera_a_conta(
    client, autenticado, conta, outro, por_dentro
):
    usuario_outro, navegador = outro
    por_dentro(conta["id"], usuario_outro.id)

    assert navegador.get(f"/contas/{conta['id']}").status_code == 200
    assert (
        navegador.put(
            f"/contas/{conta['id']}", json={"nome": "Renomeada"}
        ).status_code
        == 403
    )


def test_nao_existe_endpoint_que_adicione_membro_direto(client, autenticado, conta):
    """Entrar numa conta exige consentimento, e isso vive no servidor.

    O endpoint que criava o vínculo sem perguntar nada foi removido, não
    só escondido da interface: enquanto ele existir, alguém volta a
    chamá-lo. O caminho é `POST /contas/{id}/convites` (test_convites.py).
    """
    from src.main import app

    assert "post" not in app.openapi()["paths"].get("/contas/{conta_id}/membros", {})

    resposta = client.post(
        f"/contas/{conta['id']}/membros",
        json={"membro": "00000000-0000-0000-0000-000000000000"},
        headers=autenticado,
    )
    assert resposta.status_code == 405


def test_conta_com_transacao_nao_e_removida(client, autenticado, conta):
    client.post(
        "/transacoes/",
        json={
            "descricao": "Salario",
            "conta_id": conta["id"],
            "data_efetivacao": "2026-09-01T10:00:00Z",
            "data_retorno": "2026-09-02T10:00:00Z",
            "valor": "100.00",
            "credito": True,
        },
        headers=autenticado,
    )

    assert client.delete(f"/contas/{conta['id']}", headers=autenticado).status_code == 409


def test_usuario_nao_ve_as_contas_de_outro(client, autenticado, outro):
    usuario_outro, _ = outro

    resposta = client.get(f"/usuarios/{usuario_outro.id}/contas", headers=autenticado)

    assert resposta.status_code == 403


# --- e quem pode sair -----------------------------------------------------


@pytest.fixture
def vinculo_de_outro(conta, outro, por_dentro):
    """Segundo usuário já dentro da conta. Devolve o id do vínculo.

    Tesoureiro, para conseguir lançar no caixa padrão (só a tesouraria
    lança) — e ainda assim sem poder administrar.
    """
    usuario_outro, navegador = outro
    vinculo = por_dentro(conta["id"], usuario_outro.id, papel="tesoureiro")
    return str(vinculo.id), usuario_outro, navegador


def test_administrador_remove_membro(
    client, autenticado, conta, vinculo_de_outro
):
    vinculo, _, navegador = vinculo_de_outro

    resposta = client.delete(
        f"/contas/{conta['id']}/membros/{vinculo}", headers=autenticado
    )

    assert resposta.status_code == 204
    membros = client.get(f"/contas/{conta['id']}/membros", headers=autenticado).json()
    assert vinculo not in [m["id"] for m in membros]
    assert len(membros) == 1
    # Quem saiu perde o acesso na hora — e nem descobre que a conta existe.
    assert navegador.get(f"/contas/{conta['id']}").status_code == 404


def test_remover_membro_nao_apaga_os_lancamentos_dele(
    client, autenticado, conta, vinculo_de_outro
):
    """O dinheiro se moveu. Tirar o acesso não desfaz isso."""
    vinculo, _, navegador = vinculo_de_outro
    navegador.post(
        "/transacoes/",
        json={
            "descricao": "Mercado",
            "conta_id": conta["id"],
            "data_efetivacao": "2026-09-01T10:00:00Z",
            "valor": "80.00",
            "credito": False,
        },
    )

    assert (
        client.delete(
            f"/contas/{conta['id']}/membros/{vinculo}", headers=autenticado
        ).status_code
        == 204
    )

    lancamentos = client.get(
        f"/transacoes/?conta_id={conta['id']}", headers=autenticado
    ).json()
    assert [t["descricao"] for t in lancamentos] == ["Mercado"]


def test_nao_remove_o_unico_administrador(client, autenticado, conta):
    membros = client.get(f"/contas/{conta['id']}/membros", headers=autenticado).json()
    dono = membros[0]["id"]

    resposta = client.delete(
        f"/contas/{conta['id']}/membros/{dono}", headers=autenticado
    )

    assert resposta.status_code == 409
    assert "administrador" in resposta.json()["detail"].lower()


def test_nao_remove_quem_propos_decisao(
    client, autenticado, conta, vinculo_de_outro
):
    """O vínculo é o que assina a proposta no banco; apagá-lo apagaria ela."""
    vinculo, _, navegador = vinculo_de_outro
    proposta = navegador.post(
        f"/contas/{conta['id']}/decisoes",
        json={
            "titulo": "Compramos o quê?",
            "data_limite": "2030-01-01T00:00:00Z",
            "opcoes": [{"titulo": "Isto"}, {"titulo": "Aquilo"}],
        },
    )
    assert proposta.status_code == 201

    resposta = client.delete(
        f"/contas/{conta['id']}/membros/{vinculo}", headers=autenticado
    )

    assert resposta.status_code == 409
    assert "Compramos o quê?" in resposta.json()["detail"]


def test_remover_membro_descarta_voto_em_decisao_aberta(
    client, autenticado, conta, vinculo_de_outro
):
    """Voto em decisão aberta é intenção, não registro.

    Quem saiu da conta não opina no que ela ainda vai decidir, então o voto
    some junto — e a decisão continua de pé.
    """
    vinculo, _, navegador = vinculo_de_outro
    decisao = client.post(
        f"/contas/{conta['id']}/decisoes",
        json={
            "titulo": "Para onde vamos?",
            "data_limite": "2030-01-01T00:00:00Z",
            "opcoes": [{"titulo": "Praia"}, {"titulo": "Serra"}],
        },
        headers=autenticado,
    ).json()
    votou = navegador.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [decisao["opcoes"][0]["id"]]},
    )
    assert votou.status_code in (200, 201)

    assert (
        client.delete(
            f"/contas/{conta['id']}/membros/{vinculo}", headers=autenticado
        ).status_code
        == 204
    )

    votos = client.get(f"/decisoes/{decisao['id']}/votos", headers=autenticado).json()
    assert votos == []


def test_membro_comum_sai_da_conta_sozinho(
    client, autenticado, conta, vinculo_de_outro
):
    """Ir embora não é privilégio.

    Exigir que um proprietário autorize a saída prenderia alguém numa
    conta contra a vontade.
    """
    vinculo, _, navegador = vinculo_de_outro

    assert (
        navegador.delete(f"/contas/{conta['id']}/membros/{vinculo}").status_code
        == 204
    )
    assert navegador.get(f"/contas/{conta['id']}").status_code == 404


def test_membro_comum_nao_remove_outra_pessoa(
    client, autenticado, conta, vinculo_de_outro
):
    """Sair é direito; tirar alguém é administração."""
    _, _, navegador = vinculo_de_outro
    membros = client.get(f"/contas/{conta['id']}/membros", headers=autenticado).json()
    dono = next(m["id"] for m in membros if m["papel"] == "administrador")

    assert (
        navegador.delete(f"/contas/{conta['id']}/membros/{dono}").status_code == 403
    )


# --- o papel de quem está lendo ------------------------------------------


def test_conta_diz_o_papel_de_quem_pediu(client, autenticado, conta, outro, por_dentro):
    """A tela precisa saber o que ESTE usuário pode nesta conta.

    Antes ela deduzia de `criador == eu`, o que errava nos dois sentidos:
    quem era promovido depois ficava sem gestão, e quem criou e foi
    rebaixado continuava com ela.
    """
    usuario_outro, navegador = outro
    por_dentro(conta["id"], usuario_outro.id)

    do_dono = client.get(f"/contas/{conta['id']}", headers=autenticado).json()
    assert do_dono["meu_papel"] == "administrador"
    assert do_dono["posso_gerir"] is True

    do_membro = navegador.get(f"/contas/{conta['id']}").json()
    assert do_membro["meu_papel"] == "membro"
    assert do_membro["posso_gerir"] is False
    assert do_membro["posso_movimentar"] is False


def test_poder_lancar_ja_considera_a_politica(
    client, autenticado, conta, outro, por_dentro
):
    """Papel e política resolvidos juntos, no servidor.

    Com "tesouraria", o membro comum não lança. Com "todos", lança — e é o
    mesmo caixa, só a configuração muda.
    """
    usuario_outro, navegador = outro
    por_dentro(conta["id"], usuario_outro.id)

    assert navegador.get(f"/contas/{conta['id']}").json()["posso_lancar"] is False

    client.put(f"/contas/{conta['id']}", json={"quem_lanca": "todos"}, headers=autenticado)

    assert navegador.get(f"/contas/{conta['id']}").json()["posso_lancar"] is True
    assert client.get(f"/contas/{conta['id']}", headers=autenticado).json()["posso_lancar"] is True


def test_estranho_nao_aparece_com_papel(client, autenticado, conta):
    """Os campos de permissão sempre vêm, nunca ausentes."""
    lidas = client.get("/contas/", headers=autenticado).json()

    assert all(
        {"meu_papel", "posso_lancar", "posso_movimentar", "posso_gerir", "posso_votar"}
        <= set(c)
        for c in lidas
    )
