import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ExtratoModeloCreate(BaseModel):
    """Um extrato real enviado de propósito, para criarmos o leitor do banco."""

    banco: str = Field(min_length=2, max_length=60, description="Nome do banco")
    nome_arquivo: str = Field(min_length=1, max_length=120)
    conteudo: str = Field(description="O arquivo em base64")
    observacao: str = Field(default="", max_length=500)
    consentimento: Literal[True] = Field(
        description=(
            "A pessoa leu e aceitou a política: o arquivo é guardado por até "
            "30 dias, só para criar o leitor, e pode ser apagado antes por ela."
        )
    )


class ExtratoModeloRead(BaseModel):
    protocolo: str
    banco: str
    formato: Literal["ofx", "csv"]
    nome_arquivo: str
    enviado_em: datetime.datetime
    expira_em: datetime.datetime
