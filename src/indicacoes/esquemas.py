from datetime import datetime

from pydantic import BaseModel, Field

from src.contas.usuario import UsuarioPublico


class NivelRead(BaseModel):
    nome: str
    icone: str
    minimo: int = Field(description="Quantas pessoas trazidas para chegar a este nível.")


class TrazidoRead(BaseModel):
    usuario: UsuarioPublico
    desde: datetime


class IndicacoesRead(BaseModel):
    apelido: str = Field(description="Compõe o link: /convite/<apelido>.")
    visitas: int = Field(description="Pessoas diferentes que abriram o link.")
    trazidos: int = Field(description="Cadastros pelo link com e-mail confirmado.")
    aguardando_confirmacao: int
    nivel: NivelRead | None
    proximo_nivel: NivelRead | None
    faltam: int
    no_ranking: bool
    posicao: int | None = Field(description="Posição entre quem aparece no ranking; nulo sem trazidos.")
    pessoas: list[TrazidoRead]
    niveis: list[NivelRead]


class ItemDoRanking(BaseModel):
    posicao: int
    usuario: UsuarioPublico
    trazidos: int
    nivel: NivelRead | None
    sou_eu: bool


class RankingRead(BaseModel):
    itens: list[ItemDoRanking]
    no_ranking: bool


class RankingUpdate(BaseModel):
    aparecer: bool


class VisitaCreate(BaseModel):
    apelido: str = Field(min_length=3, max_length=21)
