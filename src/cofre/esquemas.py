"""Esquemas do cofre: chaves das pessoas e arquivos cifrados.

O servidor guarda tudo como texto opaco (base64). Ele confere forma e
tamanho, nunca conteúdo: não tem como, e esse é o ponto.
"""

import base64
import binascii
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

MIMES = Literal["image/png", "image/jpeg", "image/webp", "application/pdf"]


def _base64(valor: str) -> str:
    try:
        base64.b64decode(valor, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("base64 inválido") from exc
    return valor


class PrivadaCifrada(BaseModel):
    """A chave privada cifrada por uma chave derivada (PBKDF2) no navegador."""

    cifrado: str = Field(max_length=8000)
    iv: str = Field(max_length=32)
    sal: str = Field(max_length=64)
    # Piso: abaixo disso a frase fica barata de adivinhar com a cópia do banco.
    iteracoes: int = Field(ge=100_000, le=10_000_000)

    _b64 = field_validator("cifrado", "iv", "sal")(_base64)


class ChaveCreate(BaseModel):
    publica: str = Field(max_length=2000)
    frase: PrivadaCifrada
    recuperacao: PrivadaCifrada

    _b64 = field_validator("publica")(_base64)


class ChaveRead(BaseModel):
    publica: str
    frase: PrivadaCifrada
    recuperacao: PrivadaCifrada


class FraseUpdate(BaseModel):
    """Nova frase: a mesma chave privada, cifrada de novo no navegador."""

    frase: PrivadaCifrada


class ChaveDeArquivo(BaseModel):
    usuario_id: UUID
    chave: str = Field(max_length=2000)

    _b64 = field_validator("chave")(_base64)


class Destinatario(BaseModel):
    """Alguém que pode abrir os arquivos de um item, e a chave pública dele."""

    usuario_id: UUID
    nome: str
    publica: str | None = Field(description="Nula: a pessoa ainda não criou o cofre.")


class ArquivoCifrado(BaseModel):
    cifrado: str
    iv: str = Field(max_length=24)
    mime: MIMES
    chaves: list[ChaveDeArquivo] = Field(min_length=1, max_length=500)

    _b64 = field_validator("cifrado", "iv")(_base64)


class ConteudoRead(BaseModel):
    cifrado: str
    iv: str | None
    mime: str
    # A chave do arquivo cifrada para QUEM PEDIU. Nula: ainda não recebeu.
    chave: str | None
    # Imagem de antes do cofre: `cifrado` é a imagem aberta, e o navegador
    # deve cifrá-la e devolver (POST /anexos/{id}/cifrar).
    legado: bool = False
