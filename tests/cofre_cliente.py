"""O lado do navegador do cofre, em Python, para os testes.

Mesmos algoritmos de frontend/src/cofre/cripto.ts: RSA-OAEP 3072/SHA-256
para cada pessoa, AES-256-GCM para cada arquivo, PBKDF2-SHA256 para
derivar da frase a chave que tranca a privada. Os testes provam o ponto
principal: o servidor guarda e devolve, mas só quem tem a privada abre.
"""

import base64
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITERACOES = 100_000  # o piso do servidor; o navegador usa 600 mil
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode()


def _trancar(privada_der: bytes, segredo: str) -> dict:
    sal, iv = os.urandom(16), os.urandom(12)
    chave = PBKDF2HMAC(hashes.SHA256(), 32, sal, ITERACOES).derive(segredo.encode())
    return {"cifrado": b64(AESGCM(chave).encrypt(iv, privada_der, None)), "iv": b64(iv),
            "sal": b64(sal), "iteracoes": ITERACOES}


def destrancar(trancada: dict, segredo: str):
    chave = PBKDF2HMAC(hashes.SHA256(), 32, base64.b64decode(trancada["sal"]),
                       trancada["iteracoes"]).derive(segredo.encode())
    der = AESGCM(chave).decrypt(base64.b64decode(trancada["iv"]), base64.b64decode(trancada["cifrado"]), None)
    return serialization.load_der_private_key(der, None)


class Cofre:
    """O cofre destravado de uma pessoa: a privada aberta, só na memória."""

    def __init__(self, cliente, frase="frase de teste", codigo="CODIGO-RECUPERA"):
        self.cliente = cliente
        self.privada = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        der = self.privada.private_bytes(
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        publica = self.privada.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.corpo = {"publica": b64(publica), "frase": _trancar(der, frase),
                      "recuperacao": _trancar(der, codigo)}
        resposta = cliente.post("/cofre/chave", json=self.corpo)
        assert resposta.status_code == 201, resposta.text

    def cifrar(self, destinatarios_url: str, conteudo: bytes, mime: str) -> dict:
        """O que o navegador manda em `arquivo`, cifrado para todos os autorizados com cofre."""
        destinos = self.cliente.get(destinatarios_url).json()
        chave, iv = AESGCM.generate_key(256), os.urandom(12)
        return {
            "cifrado": b64(AESGCM(chave).encrypt(iv, conteudo, None)),
            "iv": b64(iv),
            "mime": mime,
            "chaves": [
                {"usuario_id": d["usuario_id"], "chave": b64(_publica(d["publica"]).encrypt(chave, OAEP))}
                for d in destinos if d["publica"]
            ],
        }

    def abrir(self, anexo: dict) -> bytes:
        dados = self.cliente.get(anexo["url"]).json()
        assert dados["chave"], "sem a chave deste arquivo"
        chave = self.privada.decrypt(base64.b64decode(dados["chave"]), OAEP)
        return AESGCM(chave).decrypt(base64.b64decode(dados["iv"]), base64.b64decode(dados["cifrado"]), None)

    def repassar(self, anexo: dict) -> dict:
        dados = self.cliente.get(anexo["url"]).json()
        chave = self.privada.decrypt(base64.b64decode(dados["chave"]), OAEP)
        corpo = [{"usuario_id": d["usuario_id"], "chave": b64(_publica(d["publica"]).encrypt(chave, OAEP))}
                 for d in anexo["faltam"]]
        return self.cliente.post(f"/anexos/{anexo['id']}/chaves", json=corpo)


def _publica(texto: str):
    return serialization.load_der_public_key(base64.b64decode(texto))
