from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class ContaDoPainel(BaseModel):
    id: UUID
    nome: str
    tipo: str


class MesDoPainel(BaseModel):
    mes: int = Field(ge=1, le=12)
    entradas: Decimal
    saidas: Decimal
    resultado: Decimal
    saldo_final: Decimal
    previsto: bool = Field(description="Mês que ainda não chegou: valores estimados pela média do ano.")
    entradas_ano_anterior: Decimal
    saidas_ano_anterior: Decimal


class CategoriaDoPainel(BaseModel):
    categoria_id: UUID | None
    nome: str
    icone: str
    total: Decimal
    por_mes: list[Decimal]
    media_mensal: Decimal = Field(description="Base da projeção: quanto o ritmo atual põe em cada mês que falta.")
    projetado: Decimal = Field(description="Aonde o ritmo leva até dezembro (em ano fechado, o total).")
    planejado: Decimal | None = Field(description="Soma dos planos das contas escolhidas; nulo sem plano.")
    ano_anterior: Decimal


class MetaDoPainel(BaseModel):
    id: UUID
    nome: str
    conta_nome: str
    valor_alvo: Decimal | None
    reservado: Decimal


class TotaisDoPainel(BaseModel):
    entradas: Decimal
    saidas: Decimal
    resultado: Decimal
    media_saidas: Decimal = Field(description="Média mensal de saídas nos meses já vividos.")
    poupanca: Decimal | None = Field(description="Parte das entradas que sobrou (0 a 1); nulo sem entradas.")
    saldo_inicial: Decimal
    saldo_final: Decimal = Field(description="Em ano corrente, o saldo previsto para dezembro.")
    entradas_projetadas: Decimal = Field(description="Entradas do ano com os meses que faltam previstos.")
    saidas_projetadas: Decimal
    sem_categoria: int = Field(description="Lançamentos do ano ainda sem categoria.")


class PainelAnualRead(BaseModel):
    ano: int
    mes_atual: int | None = Field(description="Mês corrente, se o ano é o atual; nulo em ano fechado ou futuro.")
    disponiveis: list[ContaDoPainel]
    contas: list[UUID] = Field(description="As contas consideradas.")
    totais: TotaisDoPainel
    meses: list[MesDoPainel]
    saidas_por_categoria: list[CategoriaDoPainel]
    entradas_por_categoria: list[CategoriaDoPainel]
    metas: list[MetaDoPainel]
