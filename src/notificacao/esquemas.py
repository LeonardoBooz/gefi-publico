import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NotificacaoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tipo: str
    titulo: str
    texto: str
    link: str
    conta_id: UUID | None
    criada_em: datetime.datetime
    lida_em: datetime.datetime | None


class NotificacoesRead(BaseModel):
    itens: list[NotificacaoRead]
    nao_lidas: int


class PreferenciasRead(BaseModel):
    email: bool
    dispositivo: bool
    aparelhos: int = Field(description="Aparelhos inscritos para receber push.")
    push_disponivel: bool = Field(description="O servidor tem as chaves VAPID.")
    chave_publica: str | None = Field(description="VAPID: o navegador precisa dela para se inscrever.")


class PreferenciasUpdate(BaseModel):
    email: bool | None = None
    dispositivo: bool | None = None


class InscricaoCreate(BaseModel):
    """O que `PushSubscription.toJSON()` do navegador entrega."""

    endpoint: str = Field(max_length=1000)
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)
    aparelho: str = Field(default="", max_length=300)

    @field_validator("endpoint")
    @classmethod
    def _https(cls, valor: str) -> str:
        # Só serviço de push de verdade: sem isto o servidor viraria
        # proxy para qualquer endereço que alguém cadastrasse.
        if not valor.startswith("https://"):
            raise ValueError("endpoint precisa ser https")
        return valor


class Desinscricao(BaseModel):
    endpoint: str = Field(max_length=1000)
