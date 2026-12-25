import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TransacaoCreate(BaseModel):
    """`usuario_id` não vem no corpo: é sempre o usuário autenticado."""

    descricao: str = Field(max_length=50, default="")
    conta_id: UUID = Field(description="Conta à qual a transação será vinculada")
    data_efetivacao: datetime.datetime
    data_retorno: datetime.datetime | None = None
    valor: Decimal = Field(gt=0, max_digits=15, decimal_places=5)
    credito: bool = False
    categoria_id: UUID | None = Field(
        default=None,
        description=(
            "Em que o dinheiro entrou ou saiu. Nulo é válido: extrato "
            "importado chega sem categoria e se classifica depois."
        ),
    )

    @model_validator(mode="after")
    def validar_datas(self):
        if self.data_retorno is not None and self.data_retorno < self.data_efetivacao:
            raise ValueError("data_retorno não pode ser anterior à data_efetivacao")
        return self


class TransacaoUpdate(BaseModel):
    descricao: str | None = Field(default=None, max_length=50)
    data_efetivacao: datetime.datetime | None = None
    data_retorno: datetime.datetime | None = None
    valor: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=5)
    credito: bool | None = None
    categoria_id: UUID | None = None


class TransacaoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    descricao: str
    usuario_id: UUID
    # A conta a que o lançamento pertence. Sem isto, a lista "Todas" não
    # diz de qual conta é cada linha, e a edição não sabe quais categorias
    # oferecer.
    conta_id: UUID | None = None
    origem: str
    identificador_externo: str | None = None
    data_criacao: datetime.datetime
    data_efetivacao: datetime.datetime
    data_retorno: datetime.datetime | None = None
    valor: Decimal
    credito: bool
    categoria_id: UUID | None = None
    # O nome junto do id: sem ele a lista teria de buscar as categorias da
    # conta só para traduzir um uuid em cada linha.
    categoria_nome: str | None = None
    categoria_icone: str | None = None
    # O depósito de valor de que este lançamento é aporte ou resgate.
    deposito_id: UUID | None = None
    deposito_nome: str | None = None
    deposito_movimento: str | None = None
    # Quantos comprovantes (fotos, PDFs, links) estão anexados.
    anexos: int = 0
    comentarios: int = 0
