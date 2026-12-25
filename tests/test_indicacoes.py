"""Convite para a plataforma: o link de cada pessoa, os níveis e o ranking."""

import pytest
from sqlalchemy import select

import src.service.sessoes as modulo_sessoes
from src.orm.models import Usuario
from src.service.erros import EmailNaoConfirmadoError
from src.service.google import IdentidadeGoogle
from src.service.sessoes import ServiceSessoes
from src.service.verificacao_email import ServiceVerificacaoEmail


def cadastrar(crua, email, convite=None, nome="Nova"):
    corpo = {"nome": nome, "ultimo_nome": "Pessoa", "email": email, "senha": "senhaforte123"}
    if convite is not None:
        corpo["convite"] = convite
    assert crua.post("/usuarios/", json=corpo).status_code == 201


def confirmar(session, crua, email):
    usuario = session.scalars(select(Usuario).where(Usuario.email == email)).one()
    token = ServiceVerificacaoEmail(session).emitir(usuario)
    assert crua.post("/auth/email/confirmar", json={"token": token}).status_code == 200


def test_cadastro_pelo_link_conta_depois_de_confirmar(session, crua, client, autenticado, usuario_confirmado):
    apelido = usuario_confirmado.apelido

    cadastrar(crua, "bia@gefi.dev", convite=f"@{apelido.upper()}")
    pendente = client.get("/indicacoes/minhas").json()
    assert (pendente["trazidos"], pendente["aguardando_confirmacao"]) == (0, 1)

    confirmar(session, crua, "bia@gefi.dev")

    minhas = client.get("/indicacoes/minhas").json()
    assert (minhas["trazidos"], minhas["aguardando_confirmacao"]) == (1, 0)
    assert minhas["nivel"]["nome"] == "Semente" and minhas["proximo_nivel"]["nome"] == "Broto"
    assert minhas["faltam"] == 2 and [p["usuario"]["nome"] for p in minhas["pessoas"]] == ["Nova"]
    aviso = client.get("/notificacoes/").json()["itens"][0]
    assert aviso["tipo"] == "convite_plataforma" and "Nova entrou no Gefi" in aviso["titulo"]
    assert "Semente" in aviso["texto"] and aviso["link"] == "/convidar"


def test_convite_invalido_e_ignorado(session, crua):
    cadastrar(crua, "solta@gefi.dev", convite="ninguem.aqui")

    usuario = session.scalars(select(Usuario).where(Usuario.email == "solta@gefi.dev")).one()
    assert usuario.convidado_por is None


def test_pelo_google_tambem_conta(session, monkeypatch, usuario_confirmado):
    monkeypatch.setattr(
        modulo_sessoes, "verificar_id_token",
        lambda _c: IdentidadeGoogle(sub="g-1", email="gu@gefi.dev", email_verificado_no_google=True,
                                    nome="Gu", sobrenome="Lima"),
    )
    with pytest.raises(EmailNaoConfirmadoError):
        ServiceSessoes(session).login_google("fake", usuario_confirmado.apelido)

    novo = session.scalars(select(Usuario).where(Usuario.email == "gu@gefi.dev")).one()
    assert novo.convidado_por == usuario_confirmado.id


def test_visita_conta_uma_vez_por_endereco(client, autenticado, usuario_confirmado, crua):
    for _ in range(3):
        assert crua.post("/indicacoes/visita", json={"apelido": usuario_confirmado.apelido}).status_code == 204
    # Apelido que não existe: mesma resposta, nada contado.
    assert crua.post("/indicacoes/visita", json={"apelido": "nao.existe"}).status_code == 204

    assert client.get("/indicacoes/minhas").json()["visitas"] == 1
    assert crua.get(f"/indicacoes/convite/{usuario_confirmado.apelido}").json()["nome"] == "Ana"
    assert crua.get("/indicacoes/convite/nao.existe").status_code == 404


def test_ranking_so_com_quem_quis_aparecer(session, crua, client, autenticado, usuario_confirmado, novo_usuario, navegador_de):
    outra = novo_usuario("carla@gefi.dev", nome="Carla")
    for i in range(3):
        cadastrar(crua, f"da-carla{i}@gefi.dev", convite=outra.apelido)
        confirmar(session, crua, f"da-carla{i}@gefi.dev")
    cadastrar(crua, "da-ana@gefi.dev", convite=usuario_confirmado.apelido)
    confirmar(session, crua, "da-ana@gefi.dev")

    # Ninguém pediu para aparecer: o ranking fica vazio.
    assert client.get("/indicacoes/ranking").json()["itens"] == []

    navegador_de("carla@gefi.dev").put("/indicacoes/ranking", json={"aparecer": True})
    ranking = client.put("/indicacoes/ranking", json={"aparecer": True}).json()

    assert [(i["usuario"]["nome"], i["trazidos"], i["sou_eu"]) for i in ranking["itens"]] == [
        ("Carla", 3, False), ("Ana", 1, True),
    ]
    assert ranking["itens"][0]["nivel"]["nome"] == "Broto"
    assert client.get("/indicacoes/minhas").json()["posicao"] == 2
