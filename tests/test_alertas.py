"""Alertas: datas que repetem, avisos uma vez só, dinheiro a preparar, fatura no extrato e agenda."""

from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from src.orm.models import Alerta, Notificacao
from src.service import alertas
from tests.test_categorizar import lancar


HOJE = date(2026, 12, 13)


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setattr(alertas, "_hoje", lambda: HOJE)


def criar(client, **extra):
    corpo = {"titulo": "Aniversário de casamento", "modelo": "aniversario_casamento",
             "data": "2020-06-01", "repeticao": "anual", "antecedencias": [30, 7, 0], **extra}
    resposta = client.post("/alertas/", json=corpo)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def avisos(session, tipo="alerta"):
    session.expire_all()
    return list(session.scalars(select(Notificacao).where(Notificacao.tipo == tipo).order_by(Notificacao.criada_em)))


def test_ocorrencias_repetem_e_ajustam_o_fim_do_mes():
    mensal = SimpleNamespace(data=date(2026, 1, 31), repeticao="mensal")
    assert alertas.ocorrencias(mensal, date(2026, 1, 1), date(2026, 4, 30)) == [
        date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
    bissexto = SimpleNamespace(data=date(2024, 2, 29), repeticao="anual")
    assert alertas.proxima(bissexto, date(2026, 3, 1)) == date(2027, 2, 28)
    semanal = SimpleNamespace(data=date(2026, 12, 1), repeticao="semanal")
    assert alertas.proxima(semanal, date(2026, 12, 13)) == date(2026, 12, 15)
    unico = SimpleNamespace(data=date(2026, 5, 1), repeticao="nenhuma")
    assert alertas.proxima(unico, date(2026, 12, 13)) is None
    assert alertas.anterior(unico, date(2026, 12, 13)) == date(2026, 5, 1)


def test_modelos_prontos(client, autenticado):
    modelos = {m["chave"]: m for m in client.get("/alertas/modelos").json()}
    assert {"aniversario_casamento", "aniversario", "fatura", "viagem"} <= set(modelos)
    assert modelos["fatura"]["repeticao"] == "mensal" and modelos["fatura"]["pede_textos"]
    assert "Comprar o presente" in modelos["aniversario_casamento"]["tarefas"]


def test_avisa_cada_antecedencia_uma_vez(session, client, autenticado):
    alerta = criar(client, tarefas=["Comprar o presente", "Reservar o restaurante"])
    assert alerta["proxima"] == "2027-06-01" and alerta["conta_tipo"] == "pessoal"
    assert alerta["google_agenda"].startswith("https://calendar.google.com/calendar/render?")
    assert "RRULE%3AFREQ%3DYEARLY" in alerta["google_agenda"]

    alertas.verificar(session, date(2027, 4, 1))
    assert avisos(session) == [], "longe ainda"
    alertas.verificar(session, date(2027, 5, 5))
    alertas.verificar(session, date(2027, 5, 6))
    [primeiro] = avisos(session)
    assert primeiro.titulo == "Faltam 27 dias: Aniversário de casamento (01/06)"
    assert "comprar o presente" in primeiro.texto

    alertas.verificar(session, date(2027, 5, 26))
    alertas.verificar(session, date(2027, 6, 1))
    alertas.verificar(session, date(2027, 6, 1))
    assert [a.titulo for a in avisos(session)][1:] == [
        "Faltam 6 dias: Aniversário de casamento (01/06)", "Hoje: Aniversário de casamento"]


def test_tarefas_recomecam_a_cada_ano(session, client, autenticado):
    alerta = criar(client, tarefas=["Comprar o presente"])
    marcado = client.put(f"/alertas/{alerta['id']}/tarefas/0", json={"feito": True}).json()
    assert marcado["tarefas"] == [{"texto": "Comprar o presente", "feito": True}]

    alertas.verificar(session, date(2027, 6, 2))  # passou: a próxima é 2028
    assert client.get(f"/alertas/{alerta['id']}").json()["tarefas"][0]["feito"] is False


def test_preparar_cria_o_projeto_e_o_aviso_diz_quanto_guardar(session, client, autenticado):
    alerta = criar(client)
    assert client.post(f"/alertas/{alerta['id']}/preparar", json={}).status_code == 409, "sem valor"

    pronto = client.post(f"/alertas/{alerta['id']}/preparar", json={"valor": "1200.00"}).json()
    assert pronto["projeto_nome"] == "Aniversário de casamento"
    assert Decimal(pronto["valor"]) == 1200 and Decimal(pronto["reservado"]) == 0
    projeto = client.get(f"/projetos/{pronto['projeto_id']}").json()
    assert Decimal(projeto["valor_alvo"]) == 1200

    alerta_orm = session.get(Alerta, alerta["id"])
    alerta_orm.antecedencias = [120]
    session.commit()
    alertas.verificar(session, date(2027, 2, 10))
    [aviso] = avisos(session)
    assert "Guardado R$ 0,00 de R$ 1.200,00." in aviso.texto
    assert "Guarde R$ 300,00 por mês" in aviso.texto  # fev→jun: 4 meses


def test_fatura_reconhecida_no_extrato(session, client, autenticado):
    pessoal = client.get("/contas/pessoal").json()
    fatura = criar(client, titulo="Fatura do Nubank", modelo="fatura", data="2026-11-10",
                   repeticao="mensal", antecedencias=[3, 0], textos=["pagto fatura"])
    assert fatura["textos"] == ["pagto fatura"]

    lancar(client, pessoal, "PAGTO FATURA NUBANK", "850.00", data="2026-12-08T12:00:00Z")

    [pago] = avisos(session, "alerta_pago")
    assert pago.titulo == "Fatura do Nubank: pagamento reconhecido" and "R$ 850,00" in pago.texto
    lida = client.get(f"/alertas/{fatura['id']}").json()
    assert lida["pagamento"]["situacao"] == "pago" and lida["pagamento"]["ocorrencia"] == "2026-12-10"
    # Paga antes: o aviso do vencimento não vem.
    alertas.verificar(session, date(2026, 12, 10))
    assert all("Hoje" not in a.titulo for a in avisos(session))


def test_fatura_sem_pagamento_avisa_o_atraso_uma_vez(session, client, autenticado):
    criado = criar(client, titulo="Condomínio", modelo="conta", data="2026-11-05", repeticao="mensal",
                   antecedencias=[0], textos=["condominio"])
    alertas.verificar(session, date(2026, 12, 6))
    assert avisos(session, "alerta_atrasado") == [], "venceu antes de o alerta existir"
    session.get(Alerta, criado["id"]).criado_em = datetime(2026, 11, 20, tzinfo=timezone.utc)
    session.commit()

    alertas.verificar(session, date(2026, 12, 6))
    alertas.verificar(session, date(2026, 12, 7))

    [atraso] = avisos(session, "alerta_atrasado")
    assert atraso.titulo == "Condomínio: não achei o pagamento" and "05/12" in atraso.texto


def test_caixa_avisa_todos_e_so_quem_criou_edita(session, client, autenticado, usuario_confirmado, novo_usuario,
                                                 navegador_de, por_dentro):
    caixa = client.post("/contas/", json={"nome": "Casa"}).json()
    membro = novo_usuario("mem@gefi.dev", nome="Mario")
    por_dentro(caixa["id"], membro.id)
    dele = navegador_de(membro.email)

    alerta = criar(client, conta_id=caixa["id"], titulo="IPTU", modelo="imposto", data="2027-02-10",
                   antecedencias=[60])
    # Criado a 59 dias da data: o aviso de 60 dias já sai, para os dois.
    assert {n.usuario_id for n in avisos(session)} == {usuario_confirmado.id, membro.id}

    visto = dele.get(f"/alertas/{alerta['id']}").json()
    assert visto["pode_editar"] is False and visto["meu"] is False
    assert dele.put(f"/alertas/{alerta['id']}", json={"titulo": "X"}).status_code == 403
    assert dele.put(f"/alertas/{alerta['id']}/tarefas/0", json={"feito": True}).status_code == 404, "sem tarefas"
    estranho = navegador_de(novo_usuario("fora@gefi.dev").email)
    assert estranho.get(f"/alertas/{alerta['id']}").status_code == 404
    assert estranho.post("/alertas/", json={"titulo": "x", "data": "2027-01-01", "conta_id": caixa["id"]}).status_code == 404
    assert client.delete(f"/alertas/{alerta['id']}").status_code == 204


def test_agenda_ics_por_segredo(client, autenticado, crua):
    criar(client, tarefas=["Comprar o presente"])
    assert client.get("/alertas/agenda").json() == {"ativa": False, "url": None}

    url = client.post("/alertas/agenda").json()["url"]
    segredo_path = url.split("/alertas/")[1]
    resposta = crua.get(f"/alertas/{segredo_path}")
    assert resposta.status_code == 200 and resposta.headers["content-type"].startswith("text/calendar")
    corpo = resposta.text
    assert "BEGIN:VCALENDAR" in corpo and "SUMMARY:Aniversário de casamento" in corpo
    assert "DTSTART;VALUE=DATE:20200601" in corpo and "RRULE:FREQ=YEARLY" in corpo
    assert "TRIGGER:-P30D" in corpo

    # Gerar de novo invalida o endereço anterior; desligar apaga.
    novo = client.post("/alertas/agenda").json()["url"]
    assert crua.get(f"/alertas/{segredo_path}").status_code == 404
    client.delete("/alertas/agenda")
    assert crua.get(f"/alertas/{novo.split('/alertas/')[1]}").status_code == 404
