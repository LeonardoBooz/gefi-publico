"""Formulário "Entre em contato" da página inicial."""

import smtplib

import pytest

from src import config
from src.controller import contato_router

MENSAGEM = {
    "nome": "Maria Visitante",
    "email": "maria@exemplo.com",
    "mensagem": "Gostei do projeto, queria conversar.",
}


@pytest.fixture
def enviados(monkeypatch):
    """Captura o que iria para o SMTP."""
    lista = []
    monkeypatch.setattr(config, "CONTATO_EMAIL", "dono@exemplo.com")
    monkeypatch.setattr(
        contato_router, "enviar_contato", lambda *args: lista.append(args)
    )
    return lista


def test_envia_sem_estar_logado(crua, enviados):
    resposta = crua.post("/contato", json=MENSAGEM)

    assert resposta.status_code == 202
    assert enviados == [
        (
            "dono@exemplo.com",
            "Maria Visitante",
            "maria@exemplo.com",
            "Gostei do projeto, queria conversar.",
        )
    ]


def test_isca_preenchida_finge_que_enviou(crua, enviados):
    resposta = crua.post("/contato", json={**MENSAGEM, "site": "http://spam"})

    assert resposta.status_code == 202
    assert enviados == []


def test_sem_destino_configurado(crua, enviados, monkeypatch):
    monkeypatch.setattr(config, "CONTATO_EMAIL", None)

    assert crua.post("/contato", json=MENSAGEM).status_code == 503
    assert enviados == []


def test_falha_no_smtp_nao_diz_que_enviou(crua, monkeypatch):
    def quebra(*_args):
        raise smtplib.SMTPServerDisconnected("caiu")

    monkeypatch.setattr(config, "CONTATO_EMAIL", "dono@exemplo.com")
    monkeypatch.setattr(contato_router, "enviar_contato", quebra)

    assert crua.post("/contato", json=MENSAGEM).status_code == 503


def test_valida_os_campos(crua, enviados):
    assert crua.post("/contato", json={**MENSAGEM, "email": "x"}).status_code == 422
    assert crua.post("/contato", json={**MENSAGEM, "mensagem": "oi"}).status_code == 422


def test_reply_to_e_o_visitante(monkeypatch):
    """O remetente é o nosso domínio; o visitante vai no Reply-To."""
    from src.notificacao import email as modulo

    capturadas = []
    monkeypatch.setattr(modulo, "SMTP_HOST", "smtp.exemplo")
    monkeypatch.setattr(modulo, "_despachar", capturadas.append)

    modulo.enviar_contato("dono@exemplo.com", "Maria", "maria@exemplo.com", "Olá!")

    (mensagem,) = capturadas
    assert mensagem["To"] == "dono@exemplo.com"
    assert mensagem["Reply-To"] == "maria@exemplo.com"
    assert mensagem["From"] == modulo.EMAIL_REMETENTE
    assert "Olá!" in mensagem.get_content()
