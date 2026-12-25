from pydantic import BaseModel, Field
from uuid import UUID, uuid4
from decimal import Decimal


class TransacaoFinanceira(BaseModel):

    id: UUID = Field(default_factory=uuid4)
    valor: Decimal = Field(max_digits=15, decimal_places=5)
    credito: bool = False
    transacao: UUID
