"""O que a API da inteligência recebe e devolve."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AcaoRead(BaseModel):
    rotulo: str
    link: str = Field(description="Caminho do app, como /projetos.")


class InsightRead(BaseModel):
    chave: str = Field(description="Estável; é por ela que se dispensa.")
    tipo: Literal["alerta", "sugestao", "observacao"]
    titulo: str
    texto: str
    provedor: str
    conta_id: UUID | None
    conta_nome: str | None
    acao: AcaoRead | None


class DispensarInsight(BaseModel):
    chave: str = Field(min_length=1, max_length=200)


class ConversaCreate(BaseModel):
    conta_id: UUID | None = Field(
        default=None, description="Abrir a conversa focada num caixa. Nulo: tudo."
    )


class ConversaResumo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    titulo: str
    conta_id: UUID | None
    atualizada_em: datetime


class MensagemRead(BaseModel):
    id: UUID
    autor: Literal["pessoa", "gefi"]
    texto: str
    provedor: str | None
    acoes: list[AcaoRead]
    sugestoes: list[str]
    criada_em: datetime


class ConversaRead(ConversaResumo):
    mensagens: list[MensagemRead]
    sugestoes_iniciais: list[str]


class PerguntaCreate(BaseModel):
    texto: str = Field(min_length=1, max_length=1000)


class ProvedorRead(BaseModel):
    id: str
    nome: str
    descricao: str
    estado: Literal["ativo", "disponivel", "em_breve"]
    acessos: list[str]
