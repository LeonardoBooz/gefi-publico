import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from src.service.apelidos import PADRAO_APELIDO

# Hífen e apóstrofo entram: "Anne-Marie", "O'Brien" são nomes legítimos e
# chegam assim do Google.
PADRAO_NOME = r"^[A-Za-zÀ-ÿ' \-]+$"

CAMPO_APELIDO = Field(
    default=None,
    min_length=3,
    max_length=20,
    pattern=PADRAO_APELIDO,
    description=(
        "Identificador público: minúsculas, dígitos, ponto e sublinhado. "
        "É por ele que outras pessoas encontram você. Em branco, o sistema "
        "sugere um a partir do e-mail."
    ),
)


def _campo_nome(descricao: str, obrigatorio: bool = True):
    return Field(
        default=... if obrigatorio else None,
        min_length=2,
        max_length=50,
        pattern=PADRAO_NOME,
        description=descricao,
    )


class UsuarioCreate(BaseModel):
    """Cadastro por senha. O e-mail ainda precisa ser confirmado depois."""

    nome: str = _campo_nome("Nome do usuário")
    meio_nome: str | None = Field(default=None, max_length=100)
    ultimo_nome: str = _campo_nome("Sobrenome do usuário")
    apelido: str | None = CAMPO_APELIDO
    email: EmailStr = Field(max_length=320)
    senha: str = Field(min_length=8, max_length=128)
    convite: str | None = Field(
        default=None, max_length=21,
        description="Apelido de quem convidou (o link /convite/<apelido>). Inválido é ignorado.",
    )


class UsuarioUpdate(BaseModel):
    """Todos os campos opcionais: aceita atualização parcial.

    Sem `senha` de propósito. Trocar senha exige provar que se sabe a atual,
    e isso é o que faz `POST /auth/senha/alterar`; deixar o campo aqui abria
    a troca a qualquer sessão, sem reautenticação nenhuma.
    """

    nome: str | None = _campo_nome("Nome do usuário", obrigatorio=False)
    meio_nome: str | None = Field(default=None, max_length=100)
    ultimo_nome: str | None = _campo_nome("Sobrenome", obrigatorio=False)
    apelido: str | None = CAMPO_APELIDO
    email: EmailStr | None = Field(default=None, max_length=320)
    conta_ativa: bool | None = None
    pesquisavel: bool | None = Field(
        default=None, description="Aparecer na busca de pessoas por aproximação"
    )


class FotoCreate(BaseModel):
    """Imagem em base64, com ou sem o prefixo `data:image/...;base64,`.

    JSON e não multipart: o `UploadFile` do FastAPI exige a dependência
    `python-multipart`, e um campo de texto resolve o mesmo problema sem
    acrescentar biblioteca ao projeto.
    """

    imagem: str = Field(min_length=16, max_length=1_200_000)


class UsuarioPublico(BaseModel):
    """O que uma pessoa pode saber de OUTRA.

    Sem e-mail, e essa é a razão de a classe existir. O e-mail identifica
    alguém fora do GEFI — dá para escrever, procurar em vazamento, cruzar
    com outro cadastro. Devolvê-lo a qualquer usuário autenticado
    transformava a API num diretório de endereços alheios.

    O apelido faz o mesmo trabalho aqui dentro: distingue duas Anas, é
    digitável de memória, e não serve para nada fora daqui.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    apelido: str
    nome: str
    ultimo_nome: str | None = None
    foto_url: str | None = Field(
        default=None, description="Endereço da foto de perfil, se houver"
    )
    # Reconhecimento de quem apoia o Gefi: só o nível, e só se a pessoa quis.
    apoio_selo: str | None = None


class UsuarioRead(BaseModel):
    """Os próprios dados de quem está autenticado. Nunca expõe `senha`.

    Só sai para a própria pessoa — para as outras existe `UsuarioPublico`.

    Sem as restrições de entrada de propósito: um nome que já está no banco
    (vindo do Google, por exemplo) não pode falhar na serialização.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nome: str
    meio_nome: str | None = None
    ultimo_nome: str | None = None
    apelido: str
    foto_url: str | None = None
    email: str
    email_verificado: bool
    data_inscricao: datetime.datetime
    conta_ativa: bool
    pesquisavel: bool = True
    tem_senha: bool = Field(
        default=True,
        description="Falso para contas que só entram por provedor externo",
    )
    administra_plataforma: bool = Field(
        default=False, description="Mostra a área de administração da plataforma"
    )
    exemplo_expira_em: datetime.datetime | None = Field(
        default=None,
        description="Preenchido só num exemplo interativo: quando ele é apagado",
    )
    apoio_selo: str | None = Field(
        default=None, description="Nível de apoio ao Gefi que os outros veem (ver /apoios)"
    )
