import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.contas.usuario import UsuarioPublico


class ProjetoCreate(BaseModel):
    """Uma poupança com objetivo: a lava-louça, a cadeira gamer."""

    nome: str = Field(min_length=2, max_length=50)
    descricao: str = Field(default="", max_length=500)
    valor_alvo: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=15,
        decimal_places=5,
        description="Estimativa do custo. Referência, não trava.",
    )


class ProjetoUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=50)
    descricao: str | None = Field(default=None, max_length=500)
    valor_alvo: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=5
    )


class ProjetoConcluir(BaseModel):
    """A compra aconteceu.

    Ou se informa `valor_efetivo` e a transação de débito é criada, ou se
    aponta `transacao_id` de um lançamento que já veio do extrato — e aí o
    valor sai dele. Os dois juntos são conflito.
    """

    valor_efetivo: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=5
    )
    transacao_id: UUID | None = Field(
        default=None,
        description="Transação já existente (importada) que é esta despesa",
    )
    descricao: str | None = Field(default=None, max_length=50)


class ProjetoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conta_id: UUID
    nome: str
    descricao: str
    valor_alvo: Decimal | None = None
    valor_efetivo: Decimal | None = None
    situacao: str
    criado_por: UUID
    data_criacao: datetime.datetime
    data_conclusao: datetime.datetime | None = None
    transacao_id: UUID | None = None
    reservado: Decimal = Field(
        default=Decimal(0),
        description="Soma das reservas: diretas e de decisões aprovadas",
    )


class ReservaCreate(BaseModel):
    """Pôr dinheiro no projeto, ou tirar dele."""

    valor: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    operacao: Literal["reservar", "liberar"] = "reservar"
    motivo: str = Field(default="", max_length=200)


class ReservaRead(BaseModel):
    id: UUID
    projeto_id: UUID
    valor: Decimal = Field(description="Positivo reservou, negativo liberou")
    feita_por: UsuarioPublico
    feita_em: datetime.datetime
    motivo: str
    decisao_id: UUID | None = Field(
        default=None, description="Preenchido quando veio de decisão aprovada"
    )


class ReservaResultado(BaseModel):
    """Ou a reserva foi feita, ou (acima do limite do caixa) virou votação."""

    reserva: ReservaRead | None = None
    decisao_id: UUID | None = Field(
        default=None,
        description="Decisão aberta porque o valor passou do limite sem votação",
    )
