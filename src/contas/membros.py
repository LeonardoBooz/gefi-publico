import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.contas.conta import PAPEL
from src.contas.usuario import UsuarioPublico


class MembroCreate(BaseModel):
    membro: UUID
    papel: PAPEL = "membro"
    contribui_desde: datetime.date | None = None


class MembroUpdate(BaseModel):
    """Troca de papel ou do primeiro mês de contribuição. Só administrador."""

    papel: PAPEL | None = None
    contribui_desde: datetime.date | None = Field(
        default=None,
        description=(
            "Primeiro mês em que a pessoa deve contribuição (o dia é "
            "ignorado). Meses anteriores ainda sem pagamento deixam de ser cobrados."
        ),
    )


class MembroRead(BaseModel):
    """O vínculo e quem é a pessoa dele.

    A identidade vem embutida porque, sem ela, a tela de membros precisava
    de uma lista de usuários para cruzar os ids — e era exatamente essa
    lista que expunha a base inteira. Resolver aqui elimina a necessidade,
    em vez de só restringir o acesso a ela.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    membro: UUID
    conta: UUID
    papel: str
    contribui_desde: datetime.date | None = None

    usuario: UsuarioPublico
    # Contexto da conta, não do perfil: diz a quem administra que aquela
    # pessoa ainda não consegue entrar. Por isso fica aqui e não em
    # UsuarioPublico, que viaja para qualquer um.
    email_confirmado: bool = True
