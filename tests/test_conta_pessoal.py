"""Conta pessoal ("Minhas finanças"): uma por usuário, só o dono vê."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.contas.membros import MembroCreate
from src.orm.models import TIPO_CONTA_PESSOAL, Conta, Usuario
from src.service import conta_pessoal
from src.service.contas import ServiceContas
from src.service.erros import ConflitoError
from src.service.sessoes import ServiceSessoes
from tests.conftest import entrar
from tests.test_google import google  # noqa: F401  (fixture)


def pessoais_de(session, usuario_id):
    return session.scalars(
        select(Conta).where(Conta.criador == usuario_id, Conta.tipo == TIPO_CONTA_PESSOAL)
    ).all()


def test_cadastro_ja_cria_a_conta_pessoal(crua, session):
    resposta = crua.post(
        "/usuarios/",
        json={"nome": "Nova", "ultimo_nome": "Pessoa", "email": "nova@gefi.dev", "senha": "Senha@Forte1"},
    )
    assert resposta.status_code == 201

    (conta,) = pessoais_de(session, resposta.json()["id"])
    assert conta.nome == "Minhas finanças"


def test_primeiro_login_google_cria_a_conta_pessoal(session, google):  # noqa: F811
    google("sub-pessoal", "google@gefi.dev")
    with pytest.raises(Exception):  # e-mail ainda não confirmado
        ServiceSessoes(session).login_google("fake")

    usuario = session.scalars(select(Usuario).where(Usuario.email == "google@gefi.dev")).one()
    assert len(pessoais_de(session, usuario.id)) == 1


def test_rota_devolve_e_cria_se_faltar(client, autenticado, usuario_confirmado, session):
    # O usuário da fixture nasce direto no ORM, sem passar pelo cadastro.
    assert pessoais_de(session, usuario_confirmado.id) == []

    primeira = client.get("/contas/pessoal")
    segunda = client.get("/contas/pessoal")

    assert primeira.status_code == 200
    assert primeira.json()["tipo"] == "pessoal"
    assert primeira.json()["id"] == segunda.json()["id"]
    assert primeira.json()["meu_papel"] == "administrador"
    assert len(pessoais_de(session, usuario_confirmado.id)) == 1


def test_aparece_na_lista_com_o_tipo(client, autenticado):
    pessoal = client.get("/contas/pessoal").json()
    client.post("/contas/", json={"nome": "Casa"}, headers=autenticado)

    tipos = {c["nome"]: c["tipo"] for c in client.get("/contas/").json()}
    assert tipos == {pessoal["nome"]: "pessoal", "Casa": "caixa"}


def test_ninguem_mais_ve(client, autenticado, novo_usuario, navegador_de):
    pessoal = client.get("/contas/pessoal").json()
    outro = novo_usuario("outro@gefi.dev")
    nav = navegador_de(outro.email)

    assert nav.get(f"/contas/{pessoal['id']}").status_code == 404


def test_nao_aceita_convite(client, autenticado, novo_usuario):
    pessoal = client.get("/contas/pessoal").json()
    outro = novo_usuario("convidado@gefi.dev")

    resposta = client.post(
        f"/contas/{pessoal['id']}/convites", json={"convidado": str(outro.id)}, headers=autenticado
    )

    assert resposta.status_code == 409


def test_nao_aceita_membro_nem_pelo_servico(session, client, autenticado, novo_usuario):
    pessoal = client.get("/contas/pessoal").json()
    outro = novo_usuario("membro@gefi.dev")

    with pytest.raises(ConflitoError):
        ServiceContas(session).adicionar_membro(pessoal["id"], MembroCreate(membro=outro.id))


def test_nao_pode_ser_removida(client, autenticado):
    pessoal = client.get("/contas/pessoal").json()

    assert client.delete(f"/contas/{pessoal['id']}", headers=autenticado).status_code == 409


def test_nao_tem_decisoes(client, autenticado):
    pessoal = client.get("/contas/pessoal").json()

    resposta = client.post(
        f"/contas/{pessoal['id']}/decisoes",
        json={
            "titulo": "Votar comigo mesmo",
            "data_limite": "2099-01-01T00:00:00Z",
            "opcoes": [{"titulo": "Sim"}, {"titulo": "Não"}],
        },
        headers=autenticado,
    )

    assert resposta.status_code == 409


def test_lanca_normalmente(client, autenticado):
    pessoal = client.get("/contas/pessoal").json()

    resposta = client.post(
        "/transacoes/",
        json={
            "descricao": "Mercado",
            "conta_id": pessoal["id"],
            "data_efetivacao": "2026-12-01T10:00:00Z",
            "valor": "80.00",
            "credito": False,
        },
        headers=autenticado,
    )

    assert resposta.status_code == 201
    assert client.get("/contas/pessoal").json()["saldo"] == "-80.00000"


def test_uma_so_por_usuario_no_banco(session, usuario_confirmado):
    conta_pessoal.criar(session, usuario_confirmado.id)
    session.commit()

    with pytest.raises(IntegrityError):
        conta_pessoal.criar(session, usuario_confirmado.id)
    session.rollback()


def test_entrar_reaproveita(client, usuario_confirmado):
    entrar(client, usuario_confirmado.email)
    assert client.get("/contas/pessoal").status_code == 200
