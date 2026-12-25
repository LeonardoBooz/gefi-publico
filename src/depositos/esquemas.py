"""Esquemas dos depósitos de valor."""

import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from src.texto import dobrar

TipoDeposito = Literal["poupanca", "fundo", "aplicacao", "titulo", "cotas"]
TipoMovimento = Literal["aporte", "resgate", "atualizacao"]


TEXTOS_POR_DEPOSITO = 10
TEXTO_MINIMO = 3

TEXTOS = Field(
    default_factory=list,
    max_length=TEXTOS_POR_DEPOSITO,
    description=(
        "Textos que identificam as movimentações deste depósito no extrato (\"COTA "
        "CAPITAL\", \"APLICACAO RDC\", \"RESGATE RDC\"). Saída importada que contém "
        "um deles vira aporte; entrada, resgate. Vazio: desligado."
    ),
)


def limpar_textos(textos: list[str]) -> list[str]:
    """Sem vazios nem repetidos; cada um com pelo menos 3 letras ("PIX" sozinho pega tudo)."""
    limpos: list[str] = []
    vistos: set[str] = set()
    for texto in textos:
        texto = " ".join(texto.split())
        if not texto:
            continue
        if len(texto) < TEXTO_MINIMO or len(texto) > 60:
            raise ValueError(f"Cada texto precisa ter de {TEXTO_MINIMO} a 60 caracteres: \"{texto}\"")
        if dobrar(texto) not in vistos:
            vistos.add(dobrar(texto))
            limpos.append(texto)
    return limpos


class DepositoCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=50)
    tipo: TipoDeposito
    instituicao: str = Field(default="", max_length=50)
    textos: list[str] = TEXTOS
    # O montante inicial é o primeiro aporte: vem de uma saída da conta.
    valor_inicial: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=2)
    data: AwareDatetime | None = None
    origem_id: UUID | None = Field(
        default=None,
        description="Saída da conta que já pagou o aporte. Sem ela, o Gefi cria a saída.",
    )

    @model_validator(mode="after")
    def _tem_montante(self):
        if self.valor_inicial is None and self.origem_id is None and not self.textos:
            raise ValueError(
                "Informe o valor inicial, aponte a saída de onde ele veio ou o texto "
                "que reconhece os débitos no extrato."
            )
        return self

    @field_validator("textos")
    @classmethod
    def _textos(cls, v: list[str]) -> list[str]:
        return limpar_textos(v)


class DepositoUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=50)
    instituicao: str | None = Field(default=None, max_length=50)
    textos: list[str] | None = Field(default=None, max_length=TEXTOS_POR_DEPOSITO)

    @field_validator("textos")
    @classmethod
    def _textos(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else limpar_textos(v)


class MovimentoCreate(BaseModel):
    tipo: TipoMovimento
    # Aporte e resgate: o valor movimentado (pode vir do lançamento apontado).
    # Atualização: o saldo que o banco mostra hoje, zero inclusive.
    valor: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    data: AwareDatetime | None = None
    origem_id: UUID | None = Field(
        default=None,
        description=(
            "Aporte: a saída da conta que pagou. Resgate: a entrada na conta que "
            "recebeu. Sem ela, o Gefi cria o lançamento."
        ),
    )
    observacao: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _coerente(self):
        if self.tipo == "atualizacao":
            if self.valor is None:
                raise ValueError("Informe o saldo atual.")
            if self.origem_id is not None:
                raise ValueError("Atualização de saldo não tem lançamento.")
        else:
            if self.valor is None and self.origem_id is None:
                raise ValueError("Informe o valor ou aponte o lançamento.")
            if self.valor is not None and self.valor == 0:
                raise ValueError("O valor precisa ser maior que zero.")
        return self


class MovimentoRead(BaseModel):
    id: UUID
    tipo: TipoMovimento
    valor: Decimal
    data: datetime.datetime
    transacao_id: UUID | None
    transacao_descricao: str | None
    observacao: str
    criado_em: datetime.datetime
    posso_desfazer: bool


class DepositoRead(BaseModel):
    id: UUID
    conta_id: UUID
    conta_nome: str
    nome: str
    tipo: TipoDeposito
    instituicao: str
    textos: list[str]
    criado_em: datetime.datetime
    encerrado_em: datetime.datetime | None
    saldo: Decimal
    aportado: Decimal
    resgatado: Decimal
    # Saldo menos o que entrou líquido (aportes − resgates).
    rendimento: Decimal
    atualizado_em: datetime.datetime | None = Field(
        description="Data da última atualização de saldo informada."
    )
    posso_movimentar: bool
    movimentos: list[MovimentoRead] = []


class Reconhecidos(BaseModel):
    """Lançamentos já existentes que o texto do depósito reconheceu."""

    aportes: int
    resgates: int
    deposito: DepositoRead


class LancamentoLivre(BaseModel):
    id: UUID
    data: datetime.datetime
    descricao: str
    valor: Decimal
    credito: bool
