import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=1, max_length=128)


class GoogleLoginRequest(BaseModel):
    """`credential` é o ID Token (JWT) devolvido pelo Google Identity Services."""

    credential: str = Field(min_length=1, max_length=8192)
    convite: str | None = Field(default=None, max_length=21, description="Apelido de quem convidou, se veio por um link.")


class ConfirmacaoRequest(BaseModel):
    token: str = Field(min_length=1, max_length=256)


class ReenvioRequest(BaseModel):
    email: EmailStr


class RedefinicaoRequest(BaseModel):
    """Troca a senha e destrava a conta bloqueada por força bruta."""

    token: str = Field(min_length=1, max_length=256)
    nova_senha: str = Field(min_length=8, max_length=128)


class AlteracaoSenhaRequest(BaseModel):
    """Troca de senha por quem já está dentro.

    `senha_atual` é obrigatória: sem ela, uma sessão emprestada, um
    computador destravado ou um XSS viram tomada permanente da conta —
    o atacante define a senha nova sem nunca ter sabido a antiga.
    """

    senha_atual: str = Field(min_length=1, max_length=128)
    nova_senha: str = Field(min_length=8, max_length=128)


class OrigemSessao(BaseModel):
    """De onde a sessão foi aberta, para o dono reconhecê-la na lista.

    É indício, não prova: os dois campos vêm do cliente e podem ser
    forjados. Servem para o usuário responder "isto fui eu?", nunca como
    critério de autorização.
    """

    ip: str | None = None
    user_agent: str | None = None


class SessaoRead(BaseModel):
    """Uma sessão viva, como o dono a vê."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    criada_em: datetime.datetime
    # Só é gravado quando o prazo desliza, então atrasa até meia janela.
    ultimo_acesso_em: datetime.datetime
    expira_em: datetime.datetime
    expira_em_absoluto: datetime.datetime
    user_agent: str | None = None
    ip: str | None = None
    atual: bool = Field(
        default=False, description="É a sessão que fez esta requisição"
    )


class SessaoEmitida(BaseModel):
    """Uso interno: o que o serviço devolve para o controller montar os
    cookies. Os valores em claro existem só aqui e no `Set-Cookie`; o banco
    guarda apenas os hashes, e nada disso aparece no corpo da resposta."""

    token: str
    csrf: str
    expira_em: datetime.datetime
    expira_em_absoluto: datetime.datetime
