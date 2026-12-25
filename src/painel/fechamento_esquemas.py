import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from src.painel.esquemas import ContaDoPainel

ESTADO_DO_PASSO = Literal["feito", "pendente", "atencao"]


class PassoDoFechamento(BaseModel):
    chave: Literal["categorizar", "depositos", "contribuicoes", "plano"]
    titulo: str
    texto: str
    estado: ESTADO_DO_PASSO
    pendentes: int = 0
    link: str | None = None
    acao: str | None = Field(default=None, description="Rótulo do botão que leva ao link.")


class CategoriaDoMes(BaseModel):
    nome: str
    icone: str
    total: Decimal
    media: Decimal = Field(description="Média dos três meses anteriores.")
    variacao: Decimal = Field(description="total - media")


class MesFechado(BaseModel):
    mes: datetime.date
    nota: str
    fechado_em: datetime.datetime


class FechamentoRead(BaseModel):
    mes: datetime.date = Field(description="Dia 1 do mês.")
    contas: list[ContaDoPainel]
    escolhidas: list[UUID]
    entradas: Decimal
    saidas: Decimal
    resultado: Decimal
    resultado_anterior: Decimal
    lancamentos: int
    passos: list[PassoDoFechamento]
    categorias: list[CategoriaDoMes]
    pode_fechar: bool = Field(description="Mês que já começou; o futuro não se fecha.")
    fechado: MesFechado | None
    fechados_no_ano: list[datetime.date]


class FechamentoCreate(BaseModel):
    nota: str = Field(default="", max_length=500)

    @field_validator("nota")
    @classmethod
    def _limpar(cls, valor: str) -> str:
        return valor.strip()
