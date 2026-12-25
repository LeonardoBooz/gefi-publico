import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Pendente(BaseModel):
    transacao_id: UUID
    descricao: str
    data: datetime.datetime
    valor: Decimal
    credito: bool
    sugestao_id: UUID | None = None
    sugestao_motivo: Literal["historico", "palavra"] | None = Field(
        default=None,
        description="historico: a conta já categorizou essa descrição; palavra: pela descrição.",
    )


class Progresso(BaseModel):
    mes: datetime.date
    total: int = Field(description="Lançamentos da conta no mês.")
    categorizados: int
    pendentes: int = Field(description="Sem categoria na conta, em qualquer mês.")


class CategorizarRead(BaseModel):
    pendentes: list[Pendente]
    progresso: Progresso


class CategoriaAplicar(BaseModel):
    categoria_id: UUID


class ConquistaDeCategorizar(BaseModel):
    id: str
    titulo: str
    descricao: str
    icone: str
    conquistada: bool


class ResumoRead(BaseModel):
    total: int = Field(description="Lançamentos que a pessoa já categorizou.")
    semanas_seguidas: int
    conquistas: list[ConquistaDeCategorizar]


class AplicadaRead(BaseModel):
    progresso: Progresso
    conquistas_novas: list[ConquistaDeCategorizar]
