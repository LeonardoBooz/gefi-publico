"""Web Push: notificação no aparelho, sem biblioteca nova.

Duas peças, ambas com o `cryptography` que o projeto já usa:

- VAPID (RFC 8292): um JWT ES256 assinado com a chave privada do servidor,
  que prova ao serviço de push do navegador (Google, Mozilla, Apple) que
  quem manda é o Gefi;
- a cifra do conteúdo (RFC 8291, `aes128gcm`): só o navegador inscrito
  abre a mensagem. O serviço de push carrega, mas não lê.

Gerar o par de chaves: `python -m src.notificacao.push`.
"""

import base64
import json
import logging
import os
import struct
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from src import config

logger = logging.getLogger("gefi.push")

# Um registro só: a mensagem cabe folgada (o navegador aceita até ~4 KB).
TAMANHO_DO_REGISTRO = 4096
VALIDADE = 12 * 3600


def b64url(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def de_b64url(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _ponto(chave: ec.EllipticCurvePublicKey) -> bytes:
    return chave.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def gerar_chaves() -> tuple[str, str]:
    """(pública, privada) em base64url, como VAPID_PUBLICA e VAPID_PRIVADA."""
    privada = ec.generate_private_key(ec.SECP256R1())
    numero = privada.private_numbers().private_value.to_bytes(32, "big")
    return b64url(_ponto(privada.public_key())), b64url(numero)


def ativo() -> bool:
    return bool(config.VAPID_PUBLICA and config.VAPID_PRIVADA)


def _privada() -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(de_b64url(config.VAPID_PRIVADA), "big"), ec.SECP256R1())


def cabecalho_vapid(endpoint: str, agora: float | None = None) -> str:
    partes = urlsplit(endpoint)
    reivindicacoes = {
        "aud": f"{partes.scheme}://{partes.netloc}",
        "exp": int((agora or time.time()) + VALIDADE),
        "sub": config.VAPID_CONTATO,
    }
    cabeca = b64url(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    corpo = b64url(json.dumps(reivindicacoes, separators=(",", ":")).encode())
    assinado = f"{cabeca}.{corpo}".encode()
    r, s = decode_dss_signature(_privada().sign(assinado, ec.ECDSA(hashes.SHA256())))
    assinatura = b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={cabeca}.{corpo}.{assinatura}, k={config.VAPID_PUBLICA}"


def _hkdf(sal: bytes, ikm: bytes, info: bytes, tamanho: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=tamanho, salt=sal, info=info).derive(ikm)


def cifrar(conteudo: bytes, p256dh: str, auth: str, sal: bytes | None = None,
           efemera: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """O corpo `aes128gcm` para um navegador (RFC 8291, seção 3)."""
    publica_do_navegador = de_b64url(p256dh)
    segredo = de_b64url(auth)
    efemera = efemera or ec.generate_private_key(ec.SECP256R1())
    minha_publica = _ponto(efemera.public_key())
    compartilhado = efemera.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), publica_do_navegador)
    )
    ikm = _hkdf(segredo, compartilhado, b"WebPush: info\x00" + publica_do_navegador + minha_publica, 32)
    sal = sal or os.urandom(16)
    chave = _hkdf(sal, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(sal, ikm, b"Content-Encoding: nonce\x00", 12)
    # \x02: delimitador do último (e único) registro.
    cifrado = AESGCM(chave).encrypt(nonce, conteudo + b"\x02", None)
    cabecalho = sal + struct.pack("!IB", TAMANHO_DO_REGISTRO, len(minha_publica)) + minha_publica
    return cabecalho + cifrado


@dataclass
class Destino:
    endpoint: str
    p256dh: str
    auth: str


def enviar(destino: Destino, mensagem: dict, cliente: httpx.Client | None = None) -> bool:
    """Manda uma notificação. Devolve False se a inscrição morreu (404/410):
    o navegador desinstalou ou a pessoa revogou, e a linha deve sair."""
    corpo = cifrar(json.dumps(mensagem, ensure_ascii=False).encode(), destino.p256dh, destino.auth)
    cabecalhos = {
        "Authorization": cabecalho_vapid(destino.endpoint),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": "86400",
        "Urgency": "normal",
    }
    try:
        resposta = (cliente or httpx).post(destino.endpoint, content=corpo, headers=cabecalhos, timeout=10)
    except httpx.HTTPError:
        logger.exception("Falha ao enviar push")
        return True
    if resposta.status_code in (404, 410):
        return False
    if resposta.status_code >= 400:
        logger.warning("Push recusado (%s): %s", resposta.status_code, resposta.text[:200])
    return True


if __name__ == "__main__":
    publica, privada = gerar_chaves()
    print(f"VAPID_PUBLICA={publica}\nVAPID_PRIVADA={privada}")
