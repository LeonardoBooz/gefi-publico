import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class CaixaApi(BaseModel):
    id: UUID
    nome: str
    saldo: Decimal
    pessoas: int


class LancamentoApi(BaseModel):
    id: UUID
    caixa_id: UUID
    descricao: str
    data: datetime.datetime
    valor: Decimal
    entrada: bool
    categoria: str | None
    origem: str


class LancamentoEnvio(BaseModel):
    descricao: str = Field(min_length=1, max_length=50)
    data: datetime.datetime
    valor: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    entrada: bool = False
    categoria: str | None = Field(default=None, max_length=60, description="Nome de uma categoria do caixa")


class CategoriaResumo(BaseModel):
    categoria: str | None
    total: Decimal


class ResumoApi(BaseModel):
    caixa_id: UUID
    desde: datetime.date | None
    ate: datetime.date | None
    entradas: Decimal
    saidas: Decimal
    saldo: Decimal
    saidas_por_categoria: list[CategoriaResumo]
