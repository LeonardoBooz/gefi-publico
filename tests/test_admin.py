"""Administração da plataforma: só para os e-mails de ADMINS_PLATAFORMA."""

import base64
import json

import pytest

from src import config
from src.service import extratos_modelo, reportes
from tests.extratos_ailos import OFX

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32).decode()


@pytest.fixture
def pastas(tmp_path, monkeypatch):
    for nome, atributo in (
        ("reportes", "REPORTES_DIRETORIO"),
        ("sugestoes", "SUGESTOES_DIRETORIO"),
        ("extratos", "EXTRATOS_MODELO_DIRETORIO"),
    ):
        monkeypatch.setattr(config, atributo, str(tmp_path / nome))
    monkeypatch.setattr(reportes, "REPORTES_DIRETORIO", str(tmp_path / "reportes"))
    monkeypatch.setattr(config, "CONTATO_EMAIL", None)
    monkeypatch.setattr(extratos_modelo, "enviar_aviso", lambda *a: None)
    return tmp_path


@pytest.fixture
def admin(client, autenticado, usuario_confirmado, monkeypatch, pastas):
    monkeypatch.setattr(config, "ADMINS_PLATAFORMA", frozenset({usuario_confirmado.email}))
    return client


@pytest.fixture
def comum(novo_usuario, navegador_de, pastas):
    return navegador_de(novo_usuario("comum@gefi.dev", nome="Comum").email)


def enviar_extrato(cliente):
    return cliente.post(
        "/extratos-modelo",
        json={"banco": "Banco X", "nome_arquivo": "x.ofx", "consentimento": True,
              "conteudo": base64.b64encode(OFX.encode()).decode(), "observacao": "App novo"},
    ).json()


@pytest.mark.parametrize(
    "caminho",
    ["/admin/resumo", "/admin/relatos", "/admin/sugestoes", "/admin/extratos-modelo"],
)
def test_quem_nao_administra_nem_ve_que_existe(comum, caminho):
    assert comum.get(caminho).status_code == 404


def test_resumo_conta_o_que_chegou(admin, comum):
    enviar_extrato(comum)
    comum.post("/sugestoes", json={"texto": "Modo escuro mais escuro", "url": "/contas"})

    resumo = admin.get("/admin/resumo").json()

    assert resumo["usuarios"] == 2
    assert resumo["extratos_modelo"] == 1
    assert resumo["sugestoes"] == 1


def test_relatos_com_captura(admin, comum):
    comum.post(
        "/reportes",
        json={"titulo": "Saldo errado", "descricao": "Dobrou", "esperado": "", "url": "/contas",
              "navegador": "Edge", "tela": PNG},
    )

    (relato,) = admin.get("/admin/relatos").json()
    tela = admin.get(f"/admin/relatos/{relato['protocolo']}/tela")

    assert relato["titulo"] == "Saldo errado"
    assert relato["usuario_email"] == "comum@gefi.dev"
    assert tela.status_code == 200
    assert tela.headers["content-type"] == "image/png"


def test_extrato_baixa_e_apaga(admin, comum, pastas):
    enviado = enviar_extrato(comum)

    (extrato,) = admin.get("/admin/extratos-modelo").json()
    arquivo = admin.get(f"/admin/extratos-modelo/{extrato['protocolo']}/arquivo")

    assert extrato["usuario_email"] == "comum@gefi.dev"
    assert extrato["observacao"] == "App novo"
    assert arquivo.text == OFX
    assert "attachment" in arquivo.headers["content-disposition"]

    assert admin.delete(f"/admin/extratos-modelo/{enviado['protocolo']}").status_code == 204
    assert admin.get("/admin/extratos-modelo").json() == []
    assert comum.get("/extratos-modelo").json() == []


def test_protocolo_invalido_e_404(admin):
    assert admin.get("/admin/extratos-modelo/..%2F..%2Fetc/arquivo").status_code == 404
    assert admin.get("/admin/relatos/nao-existe/tela").status_code == 404


def test_usuario_diz_se_administra(admin):
    assert admin.get("/auth/eu").json()["administra_plataforma"] is True
