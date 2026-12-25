from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from src.painel.esquemas import ContaDoPainel


class MesDestaque(BaseModel):
    mes: int = Field(ge=1, le=12)
    valor: Decimal


class CategoriaDaRetrospectiva(BaseModel):
    nome: str
    icone: str
    total: Decimal
    parte: Decimal = Field(description="Fatia das saídas do ano (0 a 1).")
    ano_anterior: Decimal


class LancamentoDestaque(BaseModel):
    descricao: str
    valor: Decimal
    data: date
    categoria: str | None


class PlanoDaRetrospectiva(BaseModel):
    planejadas: int = Field(description="Categorias de saída com plano no ano.")
    dentro: int = Field(description="Quantas ficaram dentro do plano.")
    estouradas: list[str]
    folga: Decimal = Field(description="Quanto sobrou somando as categorias que ficaram dentro.")


class RetrospectivaRead(BaseModel):
    ano: int
    completo: bool = Field(description="Ano já encerrado; falso enquanto ainda corre (números até hoje).")
    disponiveis: list[ContaDoPainel]
    contas: list[UUID]
    lancamentos: int
    entradas: Decimal
    saidas: Decimal
    resultado: Decimal
    poupanca: Decimal | None = Field(description="Parte das entradas que sobrou (0 a 1); nulo sem entradas.")
    resultado_ano_anterior: Decimal | None = Field(description="Nulo se o ano anterior não teve lançamentos.")
    mes_mais_caro: MesDestaque | None
    mes_mais_leve: MesDestaque | None
    categorias: list[CategoriaDaRetrospectiva] = Field(description="As que mais levaram, até cinco.")
    cresceu: CategoriaDaRetrospectiva | None = Field(description="A que mais subiu em relação ao ano anterior.")
    caiu: CategoriaDaRetrospectiva | None = Field(description="A que mais desceu em relação ao ano anterior.")
    maior_saida: LancamentoDestaque | None
    maior_entrada: LancamentoDestaque | None
    dias_sem_gastar: int
    dias_considerados: int = Field(description="Do primeiro lançamento do ano até hoje (ou 31/12).")
    dia_da_semana: int | None = Field(description="Dia em que mais saiu dinheiro: 0 é segunda, 6 é domingo.")
    categorizadas_por_voce: int
    metas_concluidas: list[str]
    reservado_no_ano: Decimal
    plano: PlanoDaRetrospectiva | None
