from pydantic import BaseModel, EmailStr, Field


class ContatoCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    email: EmailStr
    mensagem: str = Field(min_length=10, max_length=2000)
    # Isca para robô: o campo existe no HTML, escondido de quem enxerga a
    # página. Gente deixa vazio; robô que preenche tudo se denuncia.
    site: str = Field(default="", max_length=200)
