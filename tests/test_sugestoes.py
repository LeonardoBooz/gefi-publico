"""Sugestões com texto e/ou áudio: disco primeiro, e-mail depois."""

import base64
import json
import smtplib
from pathlib import Path

import pytest

from src import config
from src.service import sugestoes

WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 200
OGG = b"OggS" + b"\x00" * 200
MP4 = b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 200


def b64(bruto: bytes) -> str:
    return base64.b64encode(bruto).decode()


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    """Pasta temporária e e-mails capturados em vez de enviados."""
    enviados = []
    monkeypatch.setattr(config, "SUGESTOES_DIRETORIO", str(tmp_path))
    monkeypatch.setattr(config, "CONTATO_EMAIL", "dono@exemplo.com")
    monkeypatch.setattr(
        sugestoes, "enviar_sugestao", lambda destino, **k: enviados.append((destino, k))
    )
    return tmp_path, enviados


def pasta_de(raiz: Path, protocolo: str) -> Path:
    return raiz / protocolo


def test_so_texto(client, autenticado, ambiente):
    raiz, enviados = ambiente
    resposta = client.post("/sugestoes/", json={"texto": "Um modo de metas mensais", "url": "/contas"})

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["com_audio"] is False
    registro = json.loads((pasta_de(raiz, corpo["protocolo"]) / "sugestao.json").read_text(encoding="utf-8"))
    assert registro["texto"] == "Um modo de metas mensais"
    assert registro["audio"] is None
    assert enviados[0][0] == "dono@exemplo.com"
    assert enviados[0][1]["audio"] is None


@pytest.mark.parametrize(
    ("bruto", "extensao", "mime"),
    [(WEBM, "webm", "audio/webm"), (OGG, "ogg", "audio/ogg"), (MP4, "m4a", "audio/mp4")],
)
def test_audio_nos_tres_formatos(client, autenticado, ambiente, bruto, extensao, mime):
    raiz, enviados = ambiente
    resposta = client.post(
        "/sugestoes/",
        json={"audio": f"data:{mime};codecs=opus;base64,{b64(bruto)}", "duracao_segundos": 12},
    )

    assert resposta.status_code == 201
    pasta = pasta_de(raiz, resposta.json()["protocolo"])
    assert (pasta / f"audio.{extensao}").read_bytes() == bruto
    assert enviados[0][1]["audio"] == (bruto, f"audio.{extensao}", mime)


def test_precisa_de_texto_ou_audio(client, autenticado, ambiente):
    assert client.post("/sugestoes/", json={"texto": "  "}).status_code == 422


def test_audio_falso_e_recusado_sem_deixar_pasta(client, autenticado, ambiente):
    raiz, _ = ambiente
    resposta = client.post("/sugestoes/", json={"audio": b64(b"<script>alert(1)</script>")})

    assert resposta.status_code == 409
    assert list(raiz.iterdir()) == []


def test_audio_grande_demais(client, autenticado, ambiente, monkeypatch):
    monkeypatch.setattr(config, "SUGESTAO_AUDIO_MAX_BYTES", 100)

    resposta = client.post("/sugestoes/", json={"audio": b64(WEBM)})

    assert resposta.status_code == 409


def test_falha_no_email_nao_perde_a_sugestao(client, autenticado, ambiente, monkeypatch):
    raiz, _ = ambiente

    def quebra(*_a, **_k):
        raise smtplib.SMTPServerDisconnected("caiu")

    monkeypatch.setattr(sugestoes, "enviar_sugestao", quebra)

    resposta = client.post("/sugestoes/", json={"texto": "Funciona mesmo sem e-mail"})

    assert resposta.status_code == 201
    assert (pasta_de(raiz, resposta.json()["protocolo"]) / "sugestao.json").exists()


def test_exige_login(crua, ambiente):
    assert crua.post("/sugestoes/", json={"texto": "Sem conta"}).status_code == 401


def test_email_leva_o_audio_anexado(monkeypatch):
    from src.notificacao import email as modulo

    capturadas = []
    monkeypatch.setattr(modulo, "SMTP_HOST", "smtp.exemplo")
    monkeypatch.setattr(modulo, "_despachar", capturadas.append)

    modulo.enviar_sugestao(
        "dono@exemplo.com",
        protocolo="p1",
        nome="Ana",
        email="ana@exemplo.com",
        texto="Ideia",
        url="/contas",
        audio=(WEBM, "audio.webm", "audio/webm"),
    )

    (mensagem,) = capturadas
    assert mensagem["Reply-To"] == "ana@exemplo.com"
    (anexo,) = list(mensagem.iter_attachments())
    assert anexo.get_filename() == "audio.webm"
    assert anexo.get_content_type() == "audio/webm"
    assert anexo.get_content() == WEBM
