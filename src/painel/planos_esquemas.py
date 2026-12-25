from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class ItemDoPlano(BaseModel):
    categoria_id: UUID
    nome: str
    icone: str
    lado: str = Field(description="'saida' (limite de gasto) ou 'entrada' (meta de receber).")
    planejado: Decimal | None
    realizado: Decimal
    projetado: Decimal = Field(description="Aonde o ritmo atual leva até dezembro.")
    ano_anterior: Decimal
    sugestao: Decimal | None = Field(description="Ponto de partida: o ritmo atual, arredondado.")


class PlanoDaContaRead(BaseModel):
    conta_id: UUID
    ano: int
    pode_editar: bool
    itens: list[ItemDoPlano]


class PlanoUpdate(BaseModel):
    valor: Decimal = Field(gt=0, max_digits=13, decimal_places=2)
