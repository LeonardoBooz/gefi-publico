import datetime
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


@dataclass(frozen=True)
class FiltroTransacoes:
    """O recorte que a lista e o resumo compartilham.

    Existe como objeto para os dois olharem exatamente o mesmo conjunto.
    Com os filtros repetidos em cada consulta, o total mostrado abaixo da
    lista acabaria somando algo diferente do que está escrito nela — e um
    resumo que não bate com a lista é pior do que nenhum resumo.
    """

    conta_id: UUID | None = None
    categoria_id: UUID | None = None
    # `None` é "entradas e saídas"; True só entradas; False só saídas.
    credito: bool | None = None
    desde: datetime.date | None = None
    ate: datetime.date | None = None
    # Restringe às contas em que o usuário é membro. Nunca vem do cliente.
    visivel_para: UUID | None = None


class ResumoTransacoes(BaseModel):
    """Quanto o recorte atual soma.

    É o que dá sentido a filtrar por categoria: "Alimentação em setembro"
    sem o total é só uma lista mais curta.
    """

    quantidade: int = 0
    entradas: Decimal = Field(default=Decimal(0))
    saidas: Decimal = Field(default=Decimal(0))
    saldo: Decimal = Field(
        default=Decimal(0), description="entradas - saídas no recorte"
    )
