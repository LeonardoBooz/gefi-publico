from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from src.contas.usuario import UsuarioPublico

# Poucos e fixos: reação é para dizer "vi", "valeu", "eba", não para escrever.
EMOJIS = ("👍", "❤️", "😂", "😮", "🎉", "🙏")
Emoji = Literal["👍", "❤️", "😂", "😮", "🎉", "🙏"]


class ReacaoResumo(BaseModel):
    emoji: str
    total: int
    minha: bool
    quem: list[str] = Field(description="Nomes de quem reagiu, para o título ao passar o mouse.")


class ComentarioRead(BaseModel):
    id: UUID
    autor: UsuarioPublico
    texto: str
    criado_em: datetime
    editado_em: datetime | None
    meu: bool
    pode_apagar: bool
    mencoes: list[str] = Field(description="Apelidos mencionados que são membros do caixa.")
    reacoes: list[ReacaoResumo]


class DiscussaoRead(BaseModel):
    comentarios: list[ComentarioRead]
    reacoes: list[ReacaoResumo] = Field(description="As reações ao próprio item.")
    mencionaveis: list[UsuarioPublico] = Field(description="Membros do caixa, para completar o @.")


class ComentarioCreate(BaseModel):
    texto: str = Field(min_length=1, max_length=1000)

    @field_validator("texto")
    @classmethod
    def sem_vazio(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("O comentário está vazio")
        return valor


class ReacaoCreate(BaseModel):
    emoji: Emoji
