"""Notificações: o sino, as preferências, o e-mail e o Web Push."""

import json
import struct

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import src.service.notificacoes as modulo
from src import config
from src.notificacao import push
from tests.test_contribuicoes import caixa, minhas, pagar  # noqa: F401
from tests.test_decisoes import FUTURO


@pytest.fixture
def emails(monkeypatch):
    enviados = []
    monkeypatch.setattr(modulo, "enviar_aviso", lambda d, a, t, l: enviados.append((d, a, l)))
    return enviados


def sino(cliente):
    return cliente.get("/notificacoes/").json()


# --- o sino ---------------------------------------------------------------------


def test_declarar_chega_no_sino_e_no_email_da_tesouraria(caixa, emails):
    pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"])

    da_tesoureira = sino(caixa.tes)
    assert da_tesoureira["nao_lidas"] == 1
    [aviso] = da_tesoureira["itens"]
    assert aviso["tipo"] == "contribuicao_declarada" and aviso["link"] == f"/contas/{caixa.id}"
    assert sino(caixa.mem)["nao_lidas"] == 0, "quem declarou não é avisado do que fez"
    assert ("tes@gefi.dev", aviso["titulo"], f"{config.APP_BASE_URL}/contas/{caixa.id}") in emails


def test_marcar_lida_e_todas(caixa, emails):
    cobranca = minhas(caixa.mem, caixa)
    pagar(caixa.mem, caixa, cobranca["2026-12-01"])
    pagar(caixa.mem, caixa, cobranca["2026-11-01"])
    primeira, segunda = sino(caixa.tes)["itens"]

    assert caixa.tes.post(f"/notificacoes/{primeira['id']}/lida").status_code == 204
    assert sino(caixa.tes)["nao_lidas"] == 1
    # A notificação dos outros não existe para mim.
    assert caixa.mem.post(f"/notificacoes/{segunda['id']}/lida").status_code == 404
    assert caixa.tes.post("/notificacoes/lidas").status_code == 204
    assert sino(caixa.tes)["nao_lidas"] == 0


def test_sem_email_o_sino_continua(caixa, emails):
    assert caixa.tes.put("/notificacoes/preferencias", json={"email": False}).json()["email"] is False

    pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"])

    assert "tes@gefi.dev" not in {d for d, _, _ in emails}
    assert sino(caixa.tes)["nao_lidas"] == 1


def test_contestar_e_confirmar_avisam_quem_pagou(caixa, emails):
    cobranca = minhas(caixa.mem, caixa)
    contestado = pagar(caixa.mem, caixa, cobranca["2026-12-01"]).json()
    caixa.tes.post(f"/contas/{caixa.id}/pagamentos/{contestado['id']}/contestar", json={"motivo": "Não achei"})
    confirmado = pagar(caixa.mem, caixa, cobranca["2026-11-01"]).json()
    caixa.tes.post(f"/contas/{caixa.id}/pagamentos/{confirmado['id']}/confirmar", json={})

    tipos = [n["tipo"] for n in sino(caixa.mem)["itens"]]
    assert tipos == ["contribuicao_confirmada", "contribuicao_contestada"]


def test_convite_e_aceite(client, autenticado, novo_usuario, navegador_de):
    conta = client.post("/contas/", json={"nome": "Viagem"}).json()
    bia = novo_usuario("bia@gefi.dev", nome="Bia")
    dela = navegador_de(bia.email)

    convite = client.post(f"/contas/{conta['id']}/convites", json={"convidado": str(bia.id)})
    assert convite.status_code == 201, convite.text
    [aviso] = sino(dela)["itens"]
    assert aviso["tipo"] == "convite" and "Viagem" in aviso["titulo"]

    assert dela.post(f"/convites/{convite.json()['id']}/aceitar").status_code in (200, 201)
    assert sino(client)["itens"][0]["tipo"] == "convite_aceito"


def test_votacao_aberta_avisa_quem_vota_menos_quem_propos(client, autenticado, caixa):
    resposta = client.post(
        f"/contas/{caixa.id}/decisoes",
        json={"titulo": "Sofá novo?", "data_limite": FUTURO, "opcoes": [{"titulo": "Sim"}, {"titulo": "Não"}]},
    )
    assert resposta.status_code == 201, resposta.text

    assert sino(caixa.mem)["itens"][0]["tipo"] == "decisao_aberta"
    assert all(n["tipo"] != "decisao_aberta" for n in sino(client)["itens"])


# --- Web Push --------------------------------------------------------------------


def _b64(dados: bytes) -> str:
    return push.b64url(dados)


class Aparelho:
    """O navegador: chaves da inscrição e a decifração do RFC 8291."""

    def __init__(self):
        self.privada = ec.generate_private_key(ec.SECP256R1())
        self.publica = self.privada.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.auth = b"0123456789abcdef"

    def inscricao(self, endpoint="https://push.exemplo.dev/abc"):
        return {"endpoint": endpoint, "p256dh": _b64(self.publica), "auth": _b64(self.auth), "aparelho": "Teste"}

    def decifrar(self, corpo: bytes) -> bytes:
        sal, tamanho, n = corpo[:16], *struct.unpack("!IB", corpo[16:21])
        dele = corpo[21:21 + n]
        compartilhado = self.privada.exchange(
            ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), dele)
        )
        ikm = HKDF(hashes.SHA256(), 32, self.auth, b"WebPush: info\x00" + self.publica + dele).derive(compartilhado)
        chave = HKDF(hashes.SHA256(), 16, sal, b"Content-Encoding: aes128gcm\x00").derive(ikm)
        nonce = HKDF(hashes.SHA256(), 12, sal, b"Content-Encoding: nonce\x00").derive(ikm)
        aberto = AESGCM(chave).decrypt(nonce, corpo[21 + n:], None)
        assert tamanho == 4096 and aberto.endswith(b"\x02")
        return aberto[:-1]


def test_cifra_do_push_so_o_aparelho_abre():
    aparelho = Aparelho()
    conteudo = json.dumps({"titulo": "Olá", "texto": "ação"}).encode()

    corpo = push.cifrar(conteudo, _b64(aparelho.publica), _b64(aparelho.auth))

    assert conteudo not in corpo
    assert aparelho.decifrar(corpo) == conteudo


def test_vapid_assinado_com_a_chave_do_servidor(monkeypatch):
    publica, privada = push.gerar_chaves()
    monkeypatch.setattr(config, "VAPID_PUBLICA", publica)
    monkeypatch.setattr(config, "VAPID_PRIVADA", privada)

    cabecalho = push.cabecalho_vapid("https://fcm.googleapis.com/fcm/send/xyz", agora=1_000_000)

    token, k = cabecalho.removeprefix("vapid t=").split(", k=")
    assert k == publica
    cabeca, corpo, assinatura = token.split(".")
    reivindica = json.loads(push.de_b64url(corpo))
    assert reivindica["aud"] == "https://fcm.googleapis.com" and reivindica["exp"] == 1_000_000 + push.VALIDADE
    bruto = push.de_b64url(assinatura)
    chave = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.de_b64url(publica))
    chave.verify(
        encode_dss_signature(int.from_bytes(bruto[:32], "big"), int.from_bytes(bruto[32:], "big")),
        f"{cabeca}.{corpo}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )


@pytest.fixture
def com_push(monkeypatch):
    publica, privada = push.gerar_chaves()
    monkeypatch.setattr(config, "VAPID_PUBLICA", publica)
    monkeypatch.setattr(config, "VAPID_PRIVADA", privada)
    enviados = []

    class Resposta:
        def __init__(self, status):
            self.status_code, self.text = status, ""

    def post(url, content, headers, timeout):
        enviados.append((url, content, headers))
        return Resposta(410 if "morto" in url else 201)

    monkeypatch.setattr(push.httpx, "post", post)
    return enviados


def test_aparelho_inscrito_recebe_o_push(caixa, com_push, emails):
    aparelho = Aparelho()
    preferencias = caixa.tes.post("/notificacoes/aparelhos", json=aparelho.inscricao()).json()
    assert preferencias["aparelhos"] == 1 and preferencias["push_disponivel"] is True

    pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"])

    [(url, corpo, cabecalhos)] = com_push
    assert url == "https://push.exemplo.dev/abc"
    assert cabecalhos["Content-Encoding"] == "aes128gcm" and cabecalhos["Authorization"].startswith("vapid t=")
    mensagem = json.loads(aparelho.decifrar(corpo))
    assert "Mario" in mensagem["titulo"] and mensagem["link"] == f"/contas/{caixa.id}"


def test_inscricao_morta_sai_e_preferencia_desliga(caixa, com_push, emails):
    caixa.tes.post("/notificacoes/aparelhos", json=Aparelho().inscricao("https://push.exemplo.dev/morto"))
    pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-12-01"])
    assert caixa.tes.get("/notificacoes/preferencias").json()["aparelhos"] == 0

    caixa.tes.post("/notificacoes/aparelhos", json=Aparelho().inscricao())
    caixa.tes.put("/notificacoes/preferencias", json={"dispositivo": False})
    com_push.clear()
    pagar(caixa.mem, caixa, minhas(caixa.mem, caixa)["2026-11-01"])
    assert com_push == []


def test_endpoint_tem_de_ser_https(caixa):
    inscricao = Aparelho().inscricao("http://169.254.169.254/latest")
    assert caixa.tes.post("/notificacoes/aparelhos", json=inscricao).status_code == 422


def test_mesmo_navegador_troca_de_dono(caixa, com_push):
    inscricao = Aparelho().inscricao()
    caixa.tes.post("/notificacoes/aparelhos", json=inscricao)
    caixa.mem.post("/notificacoes/aparelhos", json=inscricao)

    assert caixa.tes.get("/notificacoes/preferencias").json()["aparelhos"] == 0
    assert caixa.mem.get("/notificacoes/preferencias").json()["aparelhos"] == 1
