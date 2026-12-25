import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from src import config


class ApoioCreate(BaseModel):
    valor: Decimal = Field(ge=config.APOIO_MINIMO, le=config.APOIO_MAXIMO, max_digits=7, decimal_places=2)


class ApoioRead(BaseModel):
    id: UUID
    valor: Decimal
    situacao: Literal["pendente", "aprovado", "expirado", "recusado"]
    pix_copia_e_cola: str | None = None
    pix_qr_base64: str | None = None
    checkout_url: str | None = None
    criado_em: datetime.datetime
    expira_em: datetime.datetime
    aprovado_em: datetime.datetime | None = None


class NivelRead(BaseModel):
    id: str
    nome: str
    a_partir_de: Decimal
    descricao: str


class ConquistaRead(BaseModel):
    id: str
    titulo: str
    descricao: str
    conquistada: bool


class ApoioConfig(BaseModel):
    habilitado: bool
    minimo: int
    maximo: int
    sugeridos: list[int]
    niveis: list[NivelRead]


class MeuApoio(BaseModel):
    total: Decimal
    nivel: NivelRead | None
    proximo: NivelRead | None
    falta_para_proximo: Decimal | None
    conquistas: list[ConquistaRead]
    visivel: bool
    historico: list[ApoioRead]


class Visibilidade(BaseModel):
    visivel: bool


class ApoiadorMural(BaseModel):
    nome: str
    nivel: str
    nivel_nome: str
    desde: datetime.date
