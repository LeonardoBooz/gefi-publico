import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.contas.conta import PAPEL
from src.contas.usuario import UsuarioPublico


class ConviteCreate(BaseModel):
    """`convidado` é o id que saiu da busca por apelido.

    Não se convida por e-mail digitado à mão aqui: quem convida encontrou a
    pessoa pelo identificador público, então ela já tem cadastro. Aceitar um
    e-mail qualquer transformaria este endpoint num verificador de quais
    endereços existem.
    """

    convidado: UUID
    papel: PAPEL = Field(
        default="membro",
        description="Papel proposto. Aplicado só se a pessoa aceitar.",
    )
    mensagem: str = Field(default="", max_length=200)
    contribui_desde: datetime.date | None = Field(
        default=None,
        description=(
            "Primeiro mês em que a pessoa deve contribuição, se o caixa "
            "cobrar. Nulo: o mês seguinte ao aceite."
        ),
    )


class ConviteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conta_id: UUID
    conta_nome: str = ""
    situacao: str
    papel: str
    contribui_desde: datetime.date | None = None
    mensagem: str
    criado_em: datetime.datetime

    # Quem convidou e quem foi convidado, pelo identificador público. Sem
    # e-mail: um convite não é motivo para entregar o endereço de ninguém.
    de: UsuarioPublico
    para: UsuarioPublico
