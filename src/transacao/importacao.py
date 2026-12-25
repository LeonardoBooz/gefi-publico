import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.integracoes.importadores.bancos import Banco

# Um mês de extrato da Ailos tem ~10 KB; 512 KB são anos. O teto mantém o
# corpo em base64 (~700 KB) abaixo do `client_max_body_size 1m` do nginx,
# sem abrir exceção no proxy como a do relato de problema.
ARQUIVO_MAX_BYTES = 512 * 1024


class ImportacaoCreate(BaseModel):
    """O arquivo em base64, como a foto de perfil.

    JSON e não multipart pelo mesmo motivo de lá: `UploadFile` exige a
    dependência `python-multipart`. E JSON mantém a proteção de CSRF que
    o resto da API tem — um `<form>` de outro site não emite JSON.

    A prévia e a importação recebem o mesmo corpo. O servidor não guarda
    nada entre uma e outra: não há arquivo pendente para expirar, limpar
    ou ser confirmado por quem não o enviou.
    """

    banco: Banco
    nome_arquivo: str = Field(default="", max_length=255)
    conteudo: str = Field(
        min_length=4,
        max_length=ARQUIVO_MAX_BYTES * 4 // 3 + 16,
        description="Bytes do arquivo em base64, sem alterar",
    )


class LinhaPrevia(BaseModel):
    data: datetime.datetime
    descricao: str
    valor: Decimal
    credito: bool
    # Já existe na conta: não será importada.
    duplicada: bool
    # Corresponde a um lançamento que o Gefi já criou (a saída de uma
    # contribuição, um aporte): esse lançamento é adotado, nada é criado.
    conciliada_com: str | None = None
    # O texto de reconhecimento de um depósito aparece na descrição: ao
    # importar, a linha vira aporte (saída) ou resgate (entrada) nele.
    deposito: str | None = None


class ImportacaoPrevia(BaseModel):
    banco: str
    formato: str
    linhas: list[LinhaPrevia]
    novas: int
    duplicadas: int
    conciliadas: int = 0
    entradas: Decimal
    saidas: Decimal
    # Este usuário já importou este mesmo arquivo. A prévia ainda mostra
    # as linhas, mas a importação será recusada.
    arquivo_ja_importado: bool
    importado_em: datetime.datetime | None = None


class ArquivoImportadoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    usuario_id: UUID
    conta_id: UUID
    nome_arquivo: str
    banco: str
    formato: str
    importado_em: datetime.datetime
    linhas_importadas: int
    linhas_ignoradas: int
