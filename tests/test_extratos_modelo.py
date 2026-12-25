"""Extratos de exemplo: envio voluntário, retenção de 30 dias, apagar antes."""

import base64
import json
from datetime import datetime, timedelta, timezone

import pytest

from src import config
from src.service import extratos_modelo
from tests.extratos_ailos import OFX

CSV = "Data;Historico;Valor\n01/12/2026;PIX RECEBIDO;100,00\n02/12/2026;MERCADO;-50,00\n"


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "EXTRATOS_MODELO_DIRETORIO", str(tmp_path))
    monkeypatch.setattr(config, "CONTATO_EMAIL", "contato@gefi.dev")
    avisos = []
    monkeypatch.setattr(
        extratos_modelo, "enviar_aviso", lambda destino, assunto, texto, link: avisos.append((destino, assunto, texto))
    )
    return tmp_path, avisos


def corpo(texto, nome="extrato.ofx", **extra):
    return {
        "banco": "Banco Exemplo",
        "nome_arquivo": nome,
        "conteudo": base64.b64encode(texto.encode()).decode(),
        "consentimento": True,
        **extra,
    }


def test_envio_guarda_o_arquivo_com_prazo_de_30_dias(client, autenticado, pasta):
    raiz, _ = pasta

    resposta = client.post("/extratos-modelo", json=corpo(OFX, observacao="Exportei pelo app"))

    assert resposta.status_code == 201
    envio = resposta.json()
    assert envio["formato"] == "ofx"
    enviado = datetime.fromisoformat(envio["enviado_em"])
    assert datetime.fromisoformat(envio["expira_em"]) - enviado == timedelta(days=30)
    guardado = raiz / envio["protocolo"]
    assert (guardado / "extrato.ofx").read_text() == OFX
    assert json.loads((guardado / "envio.json").read_text(encoding="utf-8"))["observacao"] == "Exportei pelo app"


def test_csv_tambem_vale(client, autenticado, pasta):
    resposta = client.post("/extratos-modelo", json=corpo(CSV, nome="extrato.csv"))

    assert resposta.json()["formato"] == "csv"


def test_sem_consentimento_e_recusado(client, autenticado, pasta):
    raiz, _ = pasta

    resposta = client.post("/extratos-modelo", json=corpo(OFX, consentimento=False))

    assert resposta.status_code == 422
    assert list(raiz.iterdir()) == []


def test_outro_formato_e_recusado_pelo_conteudo(client, autenticado, pasta):
    """Renomear um PDF para .ofx não engana: vale o que está dentro."""
    resposta = client.post(
        "/extratos-modelo", json=corpo("%PDF-1.7\x00\x01binario", nome="extrato.ofx")
    )

    assert resposta.status_code == 409


def test_aviso_por_email_nao_leva_o_arquivo(client, autenticado, pasta):
    _, avisos = pasta

    client.post("/extratos-modelo", json=corpo(OFX))

    ((destino, assunto, texto),) = avisos
    assert destino == "contato@gefi.dev"
    assert "Banco Exemplo" in assunto
    assert "BANKTRANLIST" not in texto and "<OFX>" not in texto


def test_cada_um_ve_e_apaga_so_os_seus(client, autenticado, pasta, novo_usuario, navegador_de):
    raiz, _ = pasta
    meu = client.post("/extratos-modelo", json=corpo(OFX)).json()
    outro = navegador_de(novo_usuario("outro@gefi.dev", nome="Outro").email)

    assert outro.get("/extratos-modelo").json() == []
    assert outro.delete(f"/extratos-modelo/{meu['protocolo']}").status_code == 404
    assert [e["protocolo"] for e in client.get("/extratos-modelo").json()] == [meu["protocolo"]]

    assert client.delete(f"/extratos-modelo/{meu['protocolo']}").status_code == 204
    assert not (raiz / meu["protocolo"]).exists()


def test_protocolo_nao_vira_caminho(client, autenticado, pasta):
    assert client.delete("/extratos-modelo/..").status_code == 404


def test_expurgo_apaga_o_que_passou_do_prazo(client, autenticado, pasta):
    raiz, _ = pasta
    envio = client.post("/extratos-modelo", json=corpo(OFX)).json()
    daqui_a_29 = datetime.now(timezone.utc) + timedelta(days=29)
    daqui_a_31 = datetime.now(timezone.utc) + timedelta(days=31)

    assert extratos_modelo.expurgar(daqui_a_29) == 0
    assert extratos_modelo.expurgar(daqui_a_31) == 1
    assert not (raiz / envio["protocolo"]).exists()


def test_excluir_a_conta_apaga_os_extratos(client, autenticado, pasta, usuario_confirmado):
    from src.orm.engine import SessionLocal
    from src.service.usuarios import ServiceUsuarios

    raiz, _ = pasta
    envio = client.post("/extratos-modelo", json=corpo(OFX)).json()

    sessao = SessionLocal()
    try:
        ServiceUsuarios(sessao).remover(usuario_confirmado.id)
    finally:
        sessao.close()

    assert not (raiz / envio["protocolo"]).exists()
