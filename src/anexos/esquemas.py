import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from src.cofre.esquemas import ArquivoCifrado, Destinatario

TipoAnexo = Literal["imagem", "documento", "link", "video", "incorporacao"]


class AnexoCreate(BaseModel):
    """Imagem e documento (PDF) em `arquivo`, CIFRADOS no navegador; os
    outros tipos em `url`.

    Em `incorporacao`, `url` pode ser o código <iframe> que o serviço
    oferece para copiar: só o endereço dele é aproveitado.
    """

    tipo: TipoAnexo
    titulo: str = Field(default="", max_length=150)
    url: str | None = Field(default=None, max_length=5000)
    arquivo: ArquivoCifrado | None = None

    @model_validator(mode="after")
    def _conteudo(self) -> "AnexoCreate":
        if self.tipo in ("imagem", "documento"):
            if self.arquivo is None:
                raise ValueError("Envie o arquivo cifrado")
            documento = self.arquivo.mime == "application/pdf"
            if documento != (self.tipo == "documento"):
                raise ValueError("Imagem é PNG, JPEG ou WebP; documento é PDF")
        elif not (self.url and self.url.strip()):
            raise ValueError("Informe o endereço")
        return self


class AnexoRead(BaseModel):
    id: UUID
    tipo: TipoAnexo
    titulo: str
    # Link: o endereço. Vídeo e incorporação: o player, para o iframe.
    # Imagem e documento: o endpoint que serve o arquivo (acesso conferido a
    # cada leitura).
    url: str
    dominio: str | None = None
    adicionado_por: UUID | None = None
    adicionado_por_nome: str | None = None
    criado_em: datetime.datetime
    posso_remover: bool
    # Imagem e documento: cifrados. `tenho_chave`: quem pediu consegue
    # abrir. `faltam`: autorizados com cofre que ainda não receberam a chave;
    # quem tem a chave repassa a eles (POST /anexos/{id}/chaves).
    cifrado: bool = False
    tenho_chave: bool = False
    legado: bool = False
    faltam: list[Destinatario] = []
