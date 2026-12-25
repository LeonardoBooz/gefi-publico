"""Entidades (empresas por domínio) e vínculo de contas. Ver docs/entidades.md."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

from src.contas.usuario import UsuarioPublico


class EntidadeCreate(BaseModel):
    """O domínio vem do e-mail de quem cria: não se escolhe."""

    nome: str = Field(min_length=2, max_length=80)

    @field_validator("nome")
    @classmethod
    def _limpar(cls, valor: str) -> str:
        valor = " ".join(valor.split())
        if len(valor) < 2:
            raise ValueError("Dê um nome à empresa")
        return valor


class EntidadeRead(BaseModel):
    id: UUID
    nome: str
    dominio: str
    verificada: bool
    verificada_em: datetime | None
    # Só para a administração: o registro a publicar no DNS.
    registro_dns: str | None
    valor_dns: str | None
    membros_ativos: int
    pendentes: int


class MinhaEntidadeRead(BaseModel):
    dominio: str
    dominio_gratuito: bool
    pode_criar: bool
    entidade: EntidadeRead | None
    papel: str | None
    situacao: str | None


class MembroDaEntidade(BaseModel):
    id: UUID
    usuario: UsuarioPublico
    # A administração vê o e-mail: é da empresa, e é por ele que decide.
    email: str
    papel: str
    situacao: str
    desde: datetime
    eu: bool


class MembroDaEntidadeUpdate(BaseModel):
    papel: Literal["administrador", "membro"] | None = None
    situacao: Literal["ativo", "suspenso", "recusado"] | None = None


class VinculoCreate(BaseModel):
    email: EmailStr


class VinculoConfirmar(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class VinculoRead(BaseModel):
    id: UUID
    email: str
    nome: str
    empresa: str | None
    pode_entrar: bool
    motivo: str | None
    desde: datetime


class TrocaRead(BaseModel):
    """Depois da troca, o navegador recarrega como a outra conta."""

    usuario_id: UUID
    email: str
    pode_voltar: bool
    voltar_para: str | None = None


# --- caixas da empresa ---------------------------------------------------


class PessoaNoCaixa(BaseModel):
    membro_id: UUID
    usuario: UsuarioPublico
    papel: str


class CaixaDaEntidade(BaseModel):
    id: UUID
    nome: str
    pessoas: list[PessoaNoCaixa]


class CaixaAnexar(BaseModel):
    conta_id: UUID


class AcessoEmLote(BaseModel):
    """Dar e tirar acesso de várias pessoas da empresa de uma vez."""

    dar: list[UUID] = Field(default_factory=list, max_length=500, description="ids de usuário")
    papel: Literal["administrador", "tesoureiro", "membro"] = "membro"
    tirar: list[UUID] = Field(default_factory=list, max_length=500, description="ids de usuário")


class Recusa(BaseModel):
    usuario_id: UUID
    motivo: str


class AcessoResultado(BaseModel):
    adicionados: int
    removidos: int
    recusados: list[Recusa]


# --- chaves da API para empresas -----------------------------------------

Escopo = Literal["leitura", "lancamentos"]


class ChaveApiCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=60)
    escopos: list[Escopo] = Field(min_length=1)


class ChaveApiRead(BaseModel):
    id: UUID
    nome: str
    prefixo: str
    escopos: list[str]
    criada_em: datetime
    ultimo_uso_em: datetime | None
    revogada_em: datetime | None


class ChaveApiCriada(ChaveApiRead):
    """A única vez em que a chave aparece inteira."""

    chave: str
