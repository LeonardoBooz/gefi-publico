"""Empresas por domínio, contas vinculadas e a API para empresas (docs/entidades.md)."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from src.orm.models import MembroEntidade, Membros, Usuario
from src.service import entidades
from tests.conftest import Navegador, entrar
from src.main import app


@pytest.fixture
def dns(monkeypatch):
    """O DNS de mentira: o que cada nome responde em TXT."""
    registros: dict[str, list[str]] = {}
    monkeypatch.setattr(entidades, "consultar_txt", lambda nome: registros.get(nome, []))
    return registros


def logar(email):
    cliente = Navegador(app)
    entrar(cliente, email)
    return cliente


def empresa_verificada(client, dns, nome="Acme"):
    criada = client.post("/entidades/", json={"nome": nome})
    assert criada.status_code == 201, criada.text
    corpo = criada.json()
    dns[corpo["registro_dns"]] = [corpo["valor_dns"]]
    verificada = client.post(f"/entidades/{corpo['id']}/verificar")
    assert verificada.status_code == 200, verificada.text
    assert verificada.json()["verificada"] is True
    return corpo["id"]


def test_dominio_so_vale_com_o_txt_publicado(novo_usuario, dns):
    novo_usuario("chefe@acme.com.br", "Chefe")
    chefe = logar("chefe@acme.com.br")

    corpo = chefe.post("/entidades/", json={"nome": "Acme"}).json()
    assert corpo["registro_dns"] == "_gefi.acme.com.br" and corpo["valor_dns"].startswith("gefi-verificacao=")
    assert chefe.post(f"/entidades/{corpo['id']}/verificar").status_code == 409

    dns["_gefi.acme.com.br"] = ["outra coisa", corpo["valor_dns"]]
    assert chefe.post(f"/entidades/{corpo['id']}/verificar").json()["verificada"] is True


def test_dominio_proprio_pode_criar(client, autenticado):
    assert client.get("/entidades/minha").json()["pode_criar"] is True


def test_gmail_nao_pode(novo_usuario):
    novo_usuario("fulano@gmail.com")
    cliente = logar("fulano@gmail.com")
    assert cliente.get("/entidades/minha").json()["dominio_gratuito"] is True
    assert cliente.post("/entidades/", json={"nome": "Minha"}).status_code == 409


def test_conta_do_dominio_so_entra_aprovada(novo_usuario, dns, session):
    novo_usuario("chefe@acme.com.br", "Chefe")
    chefe = logar("chefe@acme.com.br")
    # Quem já estava no Gefi com e-mail do domínio passa a depender da aprovação.
    bia = novo_usuario("bia@acme.com.br", "Bia")
    bia_logada = logar("bia@acme.com.br")
    entidade_id = empresa_verificada(chefe, dns)

    assert bia_logada.get("/auth/eu").status_code == 401, "sessão aberta cai quando o domínio vira da empresa"
    recusado = Navegador(app).post("/auth/login", json={"email": "bia@acme.com.br", "senha": "senhaforte123"})
    assert recusado.status_code == 403 and "aguarda a aprovação" in recusado.json()["detail"]

    [pendente] = [m for m in chefe.get(f"/entidades/{entidade_id}/membros").json() if m["situacao"] == "pendente"]
    assert pendente["email"] == "bia@acme.com.br"
    assert chefe.put(f"/entidades/{entidade_id}/membros/{pendente['id']}", json={"situacao": "ativo"}).status_code == 200
    bia_logada = logar("bia@acme.com.br")
    assert bia_logada.get("/auth/eu").json()["email"] == bia.email

    # Suspensa, cai na hora.
    chefe.put(f"/entidades/{entidade_id}/membros/{pendente['id']}", json={"situacao": "suspenso"})
    assert bia_logada.get("/auth/eu").status_code == 401


def test_quem_confirma_o_email_depois_tambem_pede(novo_usuario, dns, session):
    novo_usuario("chefe@acme.com.br", "Chefe")
    chefe = logar("chefe@acme.com.br")
    entidade_id = empresa_verificada(chefe, dns)

    nova = novo_usuario("davi@acme.com.br", "Davi")
    nova.email_verificado = False
    session.commit()
    from src.service.verificacao_email import ServiceVerificacaoEmail

    token = ServiceVerificacaoEmail(session).emitir(nova)
    assert Navegador(app).post("/auth/email/confirmar", json={"token": token}).status_code == 200
    situacoes = {m["email"]: m["situacao"] for m in chefe.get(f"/entidades/{entidade_id}/membros").json()}
    assert situacoes["davi@acme.com.br"] == "pendente"
    avisos = chefe.get("/notificacoes/").json()["itens"]
    assert any(n["tipo"] == "entidade_pedido" for n in avisos)


def test_ultimo_administrador_nao_sai(novo_usuario, dns):
    novo_usuario("chefe@acme.com.br", "Chefe")
    chefe = logar("chefe@acme.com.br")
    entidade_id = empresa_verificada(chefe, dns)
    [eu] = chefe.get(f"/entidades/{entidade_id}/membros").json()
    assert chefe.put(f"/entidades/{entidade_id}/membros/{eu['id']}", json={"papel": "membro"}).status_code == 409


def test_vinculo_exige_o_link_aberto_na_conta_que_pediu(client, autenticado, usuario_confirmado, novo_usuario, session, monkeypatch):
    enviados = []
    monkeypatch.setattr(entidades, "enviar_vinculo", lambda email, token: enviados.append((email, token)))

    assert client.post("/entidades/vinculos", json={"email": "ana@gmail.com"}).status_code == 409
    assert client.post("/entidades/vinculos", json={"email": "Ana@Acme.com.br"}).status_code == 202
    [(email, token)] = enviados
    assert email == "ana@acme.com.br"

    # Outra pessoa que recebesse o link não liga nada a ninguém.
    novo_usuario("intrusa@outra.com")
    intrusa = logar("intrusa@outra.com")
    assert intrusa.post("/entidades/vinculos/confirmar", json={"token": token}).status_code == 404

    vinculo = client.post("/entidades/vinculos/confirmar", json={"token": token})
    assert vinculo.status_code == 200, vinculo.text
    assert vinculo.json()["email"] == "ana@acme.com.br" and vinculo.json()["pode_entrar"] is True
    corporativa = session.scalars(select(Usuario).where(Usuario.email == "ana@acme.com.br")).one()
    assert corporativa.email_verificado and corporativa.senha is None
    # O link vale uma vez.
    assert client.post("/entidades/vinculos/confirmar", json={"token": token}).status_code == 404


def _vincular(client, monkeypatch, email):
    enviados = []
    monkeypatch.setattr(entidades, "enviar_vinculo", lambda e, t: enviados.append(t))
    client.post("/entidades/vinculos", json={"email": email})
    return client.post("/entidades/vinculos/confirmar", json={"token": enviados[-1]}).json()


def test_troca_vai_da_pessoal_para_a_corporativa_e_volta(client, autenticado, usuario_confirmado, monkeypatch):
    vinculo = _vincular(client, monkeypatch, "ana@acme.com.br")
    assert client.get("/entidades/sessao").json()["pode_voltar"] is False

    troca = client.post(f"/entidades/vinculos/{vinculo['id']}/entrar")
    assert troca.status_code == 200, troca.text
    assert client.get("/auth/eu").json()["email"] == "ana@acme.com.br"
    assert client.get("/entidades/vinculos").json() == [], "a corporativa nem sabe dos vínculos"
    assert client.get("/entidades/sessao").json()["voltar_para"] == usuario_confirmado.email

    assert client.post("/entidades/voltar").status_code == 200
    assert client.get("/auth/eu").json()["email"] == usuario_confirmado.email


def test_corporativa_por_conta_propria_nao_chega_na_pessoal(client, autenticado, usuario_confirmado, monkeypatch, session):
    from src.security import hash_senha

    _vincular(client, monkeypatch, "ana@acme.com.br")
    corporativa = session.scalars(select(Usuario).where(Usuario.email == "ana@acme.com.br")).one()
    corporativa.senha = hash_senha("senhaforte123")  # p.ex. a TI redefiniu a senha
    session.commit()

    ti = logar("ana@acme.com.br")
    assert ti.get("/entidades/vinculos").json() == []
    assert ti.post("/entidades/voltar").status_code == 404


def test_troca_respeita_a_suspensao(client, autenticado, novo_usuario, dns, monkeypatch, session):
    novo_usuario("chefe@acme.com.br", "Chefe")
    chefe = logar("chefe@acme.com.br")
    entidade_id = empresa_verificada(chefe, dns)
    vinculo = _vincular(client, monkeypatch, "ana@acme.com.br")
    assert vinculo["pode_entrar"] is False and "aguarda" in vinculo["motivo"]
    assert client.post(f"/entidades/vinculos/{vinculo['id']}/entrar").status_code == 403

    [ana] = [m for m in chefe.get(f"/entidades/{entidade_id}/membros").json() if m["email"] == "ana@acme.com.br"]
    chefe.put(f"/entidades/{entidade_id}/membros/{ana['id']}", json={"situacao": "ativo"})
    assert client.post(f"/entidades/vinculos/{vinculo['id']}/entrar").status_code == 200


def _empresa_com_caixa(novo_usuario, dns, session):
    novo_usuario("chefe@acme.com.br", "Chefe")
    chefe = logar("chefe@acme.com.br")
    entidade_id = empresa_verificada(chefe, dns)
    caixa = chefe.post("/contas/", json={"nome": "Viagens da equipe"}).json()
    assert chefe.post(f"/entidades/{entidade_id}/caixas", json={"conta_id": caixa["id"]}).status_code == 200
    return chefe, entidade_id, caixa["id"]


def test_acesso_em_lote_so_para_quem_e_da_empresa(novo_usuario, dns, session):
    chefe, entidade_id, caixa_id = _empresa_com_caixa(novo_usuario, dns, session)
    pessoas = [novo_usuario(f"p{i}@acme.com.br", f"P{i}") for i in range(3)]
    for p in pessoas:
        session.add(MembroEntidade(entidade_id=entidade_id, usuario_id=p.id, situacao="ativo"))
    de_fora = novo_usuario("fora@outra.com")
    session.commit()

    resultado = chefe.put(f"/entidades/{entidade_id}/caixas/{caixa_id}/acesso", json={
        "dar": [str(p.id) for p in pessoas] + [str(de_fora.id)], "papel": "membro"}).json()
    assert resultado["adicionados"] == 3
    assert [r["usuario_id"] for r in resultado["recusados"]] == [str(de_fora.id)]
    [caixa] = chefe.get(f"/entidades/{entidade_id}/caixas").json()
    assert len(caixa["pessoas"]) == 4

    resultado = chefe.put(f"/entidades/{entidade_id}/caixas/{caixa_id}/acesso",
                          json={"tirar": [str(pessoas[0].id), str(pessoas[1].id)]}).json()
    assert resultado["removidos"] == 2
    assert session.scalars(select(Membros).where(Membros.conta == caixa_id)).all().__len__() == 2


def test_quem_nao_administra_a_empresa_nao_mexe(novo_usuario, dns, session, client, autenticado):
    _, entidade_id, caixa_id = _empresa_com_caixa(novo_usuario, dns, session)
    assert client.put(f"/entidades/{entidade_id}/caixas/{caixa_id}/acesso", json={"dar": []}).status_code == 404
    assert client.delete(f"/entidades/{entidade_id}/caixas/{caixa_id}").status_code == 404
    assert client.get(f"/entidades/{entidade_id}/caixas").status_code == 404
    assert client.get(f"/entidades/{entidade_id}/membros").status_code == 404
    assert client.post(f"/entidades/{entidade_id}/chaves", json={"nome": "xx", "escopos": ["leitura"]}).status_code == 404


def test_api_le_e_envia_so_nos_caixas_da_empresa(novo_usuario, dns, session, usuario_confirmado):
    chefe, entidade_id, caixa_id = _empresa_com_caixa(novo_usuario, dns, session)
    criada = chefe.post(f"/entidades/{entidade_id}/chaves", json={"nome": "ERP", "escopos": ["leitura", "lancamentos"]})
    assert criada.status_code == 201
    chave = criada.json()["chave"]
    assert chave.startswith("gefi_") and "chave" not in chefe.get(f"/entidades/{entidade_id}/chaves").json()[0]
    api = Navegador(app)
    api.headers["Authorization"] = f"Bearer {chave}"

    corpo = {"descricao": "Passagem SP", "data": datetime(2026, 12, 10, tzinfo=timezone.utc).isoformat(),
             "valor": "850.00"}
    enviado = api.post(f"/v1/caixas/{caixa_id}/lancamentos", json=corpo, headers={"Idempotency-Key": "erp-1"})
    assert enviado.status_code == 201, enviado.text
    assert enviado.json()["origem"] == "api"
    de_novo = api.post(f"/v1/caixas/{caixa_id}/lancamentos", json=corpo, headers={"Idempotency-Key": "erp-1"})
    assert de_novo.status_code == 200 and de_novo.json()["id"] == enviado.json()["id"]

    [caixa] = api.get("/v1/caixas").json()
    assert caixa["id"] == caixa_id and float(caixa["saldo"]) == -850
    assert len(api.get(f"/v1/caixas/{caixa_id}/lancamentos").json()) == 1
    resumo = api.get(f"/v1/caixas/{caixa_id}/resumo").json()
    assert float(resumo["saidas"]) == 850

    # A conta pessoal de ninguém, nem um caixa fora da empresa.
    from src.service import conta_pessoal

    pessoal = conta_pessoal.garantir(session, usuario_confirmado.id)
    session.commit()
    assert api.get(f"/v1/caixas/{pessoal.id}/lancamentos").status_code == 404

    sem = Navegador(app).get("/v1/caixas")
    assert sem.status_code == 401 and sem.headers["www-authenticate"].startswith("Bearer")

    chave_id = chefe.get(f"/entidades/{entidade_id}/chaves").json()[0]["id"]
    chefe.delete(f"/entidades/{entidade_id}/chaves/{chave_id}")
    assert api.get("/v1/caixas").status_code == 401


def test_escopo_de_leitura_nao_envia(novo_usuario, dns, session):
    chefe, entidade_id, caixa_id = _empresa_com_caixa(novo_usuario, dns, session)
    chave = chefe.post(f"/entidades/{entidade_id}/chaves", json={"nome": "BI", "escopos": ["leitura"]}).json()["chave"]
    api = Navegador(app)
    api.headers["Authorization"] = f"Bearer {chave}"
    corpo = {"descricao": "x", "data": "2026-12-10T12:00:00Z", "valor": "1"}
    assert api.post(f"/v1/caixas/{caixa_id}/lancamentos", json=corpo, headers={"Idempotency-Key": "a"}).status_code == 403
