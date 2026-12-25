import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

NOME = Field(
    min_length=2,
    max_length=50,
    pattern=r"^[A-Za-zÀ-ÿ ]+$",
    description="Nome da conta",
)


QUEM_LANCA = Literal["tesouraria", "todos"]
PAPEL = Literal["administrador", "tesoureiro", "membro"]
EXCESSO = Literal["usa_livre", "bloqueia"]


class ContaCreate(BaseModel):
    """`criador` não vem no corpo: é sempre o usuário autenticado."""

    nome: str = NOME
    regras_decisao_id: UUID | None = None
    quem_lanca: QUEM_LANCA = Field(
        default="tesouraria",
        description=(
            "'tesouraria': só tesoureiros e administradores lançam; "
            "'todos': qualquer membro lança"
        ),
    )
    exige_alvo_para_concluir: bool = Field(
        default=False,
        description="Exige o valor_alvo inteiro reservado antes de concluir",
    )
    ao_exceder_reservado: EXCESSO = Field(
        default="usa_livre",
        description=(
            "Compra acima do reservado: 'usa_livre' puxa do saldo livre, "
            "'bloqueia' recusa e exige nova decisão. Sobra sempre volta."
        ),
    )


class ContaUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=50)
    regras_decisao_id: UUID | None = None
    quem_lanca: QUEM_LANCA | None = None
    exige_alvo_para_concluir: bool | None = None
    ao_exceder_reservado: EXCESSO | None = None
    # Contribuição: mandar `contribuicao_valor: null` desliga. Ligada, os
    # três campos precisam ter valor (no corpo ou já guardados).
    contribuicao_valor: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=2,
        description="Valor mensal, igual para todos. Nulo desliga a contribuição.",
    )
    contribuicao_dia: int | None = Field(
        default=None, ge=1, le=28, description="Dia do vencimento (1 a 28)"
    )
    contribuicao_inicio: datetime.date | None = Field(
        default=None, description="Mês de início; o dia é ignorado"
    )
    reserva_votacao_acima: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=2,
        description=(
            "Reserva em projeto acima deste valor vira votação. Nulo: a "
            "tesouraria reserva direto, qualquer valor."
        ),
    )


class ContaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nome: str
    data_criacao: datetime.datetime
    criador: UUID
    tipo: str = Field(
        default="caixa",
        description="'pessoal' (Minhas finanças, só o dono vê) ou 'caixa' (compartilhado)",
    )
    regras_decisao_id: UUID | None = None
    quem_lanca: str
    exige_alvo_para_concluir: bool
    ao_exceder_reservado: str
    contribuicao_valor: Decimal | None = None
    contribuicao_dia: int | None = None
    contribuicao_inicio: datetime.date | None = None
    reserva_votacao_acima: Decimal | None = None
    # O que QUEM PEDIU pode fazer aqui, já resolvido. A tela não refaz a
    # regra (papel + política): errar uma das metades era fácil demais.
    meu_papel: PAPEL | None = None
    posso_lancar: bool = False
    posso_movimentar: bool = Field(
        default=False, description="Tesouraria: concluir e cancelar projetos"
    )
    posso_gerir: bool = Field(
        default=False, description="Administrador: membros, regras e configurações"
    )
    posso_votar: bool = Field(
        default=False, description="Tem voto pela regra padrão da conta"
    )

    saldo: Decimal = Field(
        default=Decimal(0),
        description="Derivado das transações (créditos - débitos)",
    )
    reservado: Decimal = Field(
        default=Decimal(0),
        description="Comprometido com projetos ainda abertos",
    )
    livre: Decimal = Field(
        default=Decimal(0),
        description="saldo - reservado: o que ainda dá para comprometer",
    )
