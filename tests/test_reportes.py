"""Reporte de problema: o que grava, o que recusa e o que não guarda."""

import base64
import json
import struct
import zlib
from pathlib import Path

import pytest

from src import config
from src.service import reportes


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    """Redireciona os relatos para um diretório descartável."""
    destino = tmp_path / "reportes"
    destino.mkdir()
    monkeypatch.setattr(reportes, "REPORTES_DIRETORIO", str(destino))
    return destino


def png(largura: int = 2, altura: int = 2) -> str:
    """Um PNG de verdade, em base64 — sem depender de Pillow.

    Precisa ser um PNG válido de fato: o serviço confere a assinatura, e um
    teste com bytes inventados não provaria nada sobre o caminho real.
    """

    def bloco(tipo: bytes, dados: bytes) -> bytes:
        return (
            struct.pack(">I", len(dados))
            + tipo
            + dados
            + struct.pack(">I", zlib.crc32(tipo + dados))
        )

    cabecalho = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    pixel = b"\xff\x00\x00"
    linhas = b"".join(b"\x00" + pixel * largura for _ in range(altura))
    bruto = (
        b"\x89PNG\r\n\x1a\n"
        + bloco(b"IHDR", cabecalho)
        + bloco(b"IDAT", zlib.compress(linhas))
        + bloco(b"IEND", b"")
    )
    return base64.b64encode(bruto).decode()


def relatos(pasta: Path) -> list[dict]:
    return [
        json.loads((p / "relato.json").read_text(encoding="utf-8"))
        for p in sorted(pasta.iterdir())
    ]


def test_grava_o_relato_em_arquivo(client, autenticado, pasta):
    resposta = client.post(
        "/reportes/",
        json={
            "titulo": "O saldo aparece dobrado",
            "descricao": "Lancei 10 e o cartao mostra 20.",
            "esperado": "Mostrar 10.",
            "url": "http://localhost:5173/contas",
            "navegador": "Chrome 141 · 1920x1080",
        },
        headers=autenticado,
    )

    assert resposta.status_code == 201
    protocolo = resposta.json()["protocolo"]
    assert resposta.json()["com_tela"] is False

    (gravado,) = relatos(pasta)
    assert gravado["protocolo"] == protocolo
    assert gravado["titulo"] == "O saldo aparece dobrado"
    assert gravado["url"] == "http://localhost:5173/contas"
    assert gravado["tela"] is None


def test_grava_a_captura_ao_lado_do_relato(client, autenticado, pasta):
    resposta = client.post(
        "/reportes/",
        json={
            "titulo": "Botao sobreposto",
            "descricao": "O botao de lancar fica por cima do menu.",
            "tela": f"data:image/png;base64,{png()}",
        },
        headers=autenticado,
    )

    assert resposta.status_code == 201
    assert resposta.json()["com_tela"] is True

    (unica,) = list(pasta.iterdir())
    imagem = unica / "tela.png"
    assert imagem.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    gravado = json.loads((unica / "relato.json").read_text())
    assert gravado["tela"] == "tela.png"


def test_recusa_captura_que_nao_e_png(client, autenticado, pasta):
    """Conteúdo, e não o que o cliente disse que era.

    Um endpoint que grava em disco o que chega com extensão `.png` é a
    porta pela qual um upload vira problema.
    """
    disfarcado = base64.b64encode(b"<?php echo 1; ?>").decode()

    resposta = client.post(
        "/reportes/",
        json={
            "titulo": "Reporte com anexo estranho",
            "descricao": "Nao e imagem nenhuma.",
            "tela": f"data:image/png;base64,{disfarcado}",
        },
        headers=autenticado,
    )

    assert resposta.status_code == 409
    assert not list(pasta.iterdir())


def test_recusa_captura_grande_demais(client, autenticado, pasta, monkeypatch):
    monkeypatch.setattr(reportes, "REPORTE_TELA_MAX_BYTES", 32)

    resposta = client.post(
        "/reportes/",
        json={
            "titulo": "Captura enorme",
            "descricao": "Passa do teto configurado.",
            "tela": png(64, 64),
        },
        headers=autenticado,
    )

    assert resposta.status_code == 409
    assert not list(pasta.iterdir())


def test_o_relato_nao_guarda_cookie_nem_csrf(client, autenticado, pasta):
    """O arquivo existe para ser aberto e compartilhado.

    Se o relato carregasse o cookie de sessão de quem reportou, mandar o
    arquivo para alguém seria mandar junto a sessão dele.
    """
    client.post(
        "/reportes/",
        json={
            "titulo": "Qualquer coisa",
            "descricao": "Qualquer descricao.",
            "navegador": "Chrome 141",
        },
        headers=autenticado,
    )

    (gravado,) = relatos(pasta)
    texto = json.dumps(gravado).lower()
    assert config.COOKIE_SESSAO.lower() not in texto
    assert config.COOKIE_CSRF.lower() not in texto
    assert "csrf" not in texto
    assert set(gravado) == {
        "protocolo",
        "quando",
        "titulo",
        "descricao",
        "esperado",
        "url",
        "navegador",
        "usuario_id",
        "usuario_email",
        "tela",
    }


def test_reporte_exige_sessao(client, pasta):
    resposta = client.post(
        "/reportes/",
        json={"titulo": "Sem entrar", "descricao": "Nao deveria gravar nada."},
    )

    assert resposta.status_code == 401
    assert not list(pasta.iterdir())


def test_titulo_curto_demais_e_recusado(client, autenticado, pasta):
    resposta = client.post(
        "/reportes/",
        json={"titulo": "x", "descricao": "Descricao suficiente."},
        headers=autenticado,
    )

    assert resposta.status_code == 422
    assert not list(pasta.iterdir())
