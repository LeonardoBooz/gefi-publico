"""Hash de senha (bcrypt) e geração/derivação de tokens de sessão."""

import base64
import hashlib
import secrets

import bcrypt

from src.config import BCRYPT_ROUNDS

TAMANHO_TOKEN_BYTES = 32


def _preparar(senha: str) -> bytes:
    """Normaliza a senha para caber no limite de 72 bytes do bcrypt.

    Sem isto o bcrypt truncaria silenciosamente em 72 bytes — o que, com
    UTF-8, pode acontecer bem antes dos 128 caracteres que o schema aceita.
    Pré-hash SHA-256 + base64 mantém a entropia inteira em 44 bytes.
    """
    return base64.b64encode(hashlib.sha256(senha.encode("utf-8")).digest())


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(_preparar(senha), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()


def verificar_senha(senha: str, hash_armazenado: str) -> bool:
    try:
        return bcrypt.checkpw(_preparar(senha), hash_armazenado.encode())
    except (ValueError, TypeError):
        return False


def gerar_token() -> str:
    """Token opaco entregue ao cliente. Só existe em claro nesta resposta."""
    return secrets.token_urlsafe(TAMANHO_TOKEN_BYTES)


def hash_token(token: str) -> str:
    """O banco guarda só o hash: vazamento da tabela não entrega sessões vivas.

    SHA-256 puro (sem bcrypt) é adequado aqui porque o token já tem 256 bits
    de entropia aleatória — não há o que adivinhar por força bruta.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def conferir_hash(candidato: str, hash_armazenado: str) -> bool:
    """Compara em tempo constante, para não vazar o hash byte a byte.

    O `==` de string sai no primeiro byte diferente; quem consegue medir o
    tempo com precisão suficiente descobre o valor esperado tentativa a
    tentativa. Usado na conferência do token CSRF.
    """
    return secrets.compare_digest(hash_token(candidato), hash_armazenado)
