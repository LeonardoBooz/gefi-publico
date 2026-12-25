from pydantic import BaseModel, Field, model_validator

# Teto em caracteres de base64, para o corpo ser recusado na validação e
# não depois de montado. O tamanho real, em bytes, é conferido de novo ao
# decodificar (ver src/service/sugestoes.py).
MAX_AUDIO_BASE64 = 3_000_000


class SugestaoCreate(BaseModel):
    """Texto, áudio, ou os dois. Pelo menos um."""

    texto: str = Field(default="", max_length=4000)
    # Áudio em base64, com ou sem o prefixo `data:audio/...;base64,`. O
    # formato é conferido pelos bytes, não pelo que o cliente declara.
    audio: str | None = Field(default=None, max_length=MAX_AUDIO_BASE64)
    duracao_segundos: int | None = Field(default=None, ge=0, le=180)
    url: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def algum_conteudo(self):
        if len(self.texto.strip()) < 3 and not self.audio:
            raise ValueError("Escreva a sugestão ou grave um áudio")
        return self


class SugestaoRecebida(BaseModel):
    protocolo: str
    com_audio: bool
