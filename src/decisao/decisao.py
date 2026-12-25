import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OpcaoCreate(BaseModel):
    """Uma alternativa da votação.

    Ou aponta um projeto que já existe, ou traz um título avulso. Quando
    aponta projeto, o valor é o quanto aquela opção destina a ele.
    """

    titulo: str = Field(min_length=1, max_length=100)
    projeto_id: UUID | None = None
    valor: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=5
    )
    # Vencendo, cria um projeto com o título da opção e reserva `valor`
    # nele. É a terceira via, ao lado de "projeto que já existe" e "avulsa".
    cria_projeto: bool = False
    projeto_alvo: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=5,
        description="Custo estimado do projeto criado. Só com cria_projeto.",
    )

    @model_validator(mode="after")
    def _um_destino(self) -> "OpcaoCreate":
        if self.cria_projeto:
            if self.projeto_id is not None:
                raise ValueError("A opção aponta um projeto existente ou cria um novo, não os dois")
            if not 2 <= len(self.titulo.strip()) <= 50:
                raise ValueError("Opção que cria projeto precisa de título entre 2 e 50 caracteres (vira o nome do projeto)")
        elif self.projeto_alvo is not None:
            raise ValueError("projeto_alvo só vale para opção que cria projeto")
        return self


class OpcaoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    titulo: str
    projeto_id: UUID | None = None
    # O nome junto com o id: sem ele a tela mostraria um valor sem dizer
    # para onde ele vai, e teria de buscar os projetos da conta só para
    # traduzir um uuid.
    projeto_nome: str | None = None
    valor: Decimal | None = None
    cria_projeto: bool = False
    projeto_alvo: Decimal | None = None


class DecisaoCreate(BaseModel):
    """Um tópico em votação, com as opções que disputam o mesmo dinheiro."""

    titulo: str = Field(min_length=2, max_length=100)
    descricao: str = Field(default="", max_length=500)
    valor_em_disputa: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=5
    )
    regra_id: UUID | None = Field(
        default=None, description="Nulo herda a regra da conta"
    )
    data_limite: datetime.datetime
    opcoes: list[OpcaoCreate] = Field(min_length=2)

    @model_validator(mode="after")
    def opcoes_sem_titulo_repetido(self):
        titulos = [o.titulo.strip().lower() for o in self.opcoes]
        if len(titulos) != len(set(titulos)):
            raise ValueError("Há opções com o mesmo título")
        return self


class VotoCreate(BaseModel):
    """Preferência ordenada: o primeiro da lista é o preferido.

    Não é obrigatório classificar todas as opções.
    """

    preferencias: list[UUID] = Field(min_length=1)

    @model_validator(mode="after")
    def sem_opcao_repetida(self):
        if len(self.preferencias) != len(set(self.preferencias)):
            raise ValueError("A mesma opção aparece duas vezes")
        return self


class VotoRead(BaseModel):
    """Em votação anônima, `preferencias` vem vazio para todo mundo."""

    membro_id: UUID
    preferencias: list[UUID] = Field(default_factory=list)


class ResultadoRead(BaseModel):
    vencedora: UUID | None = None
    placar: dict[UUID, int] = Field(default_factory=dict)
    empatadas: list[UUID] = Field(default_factory=list)
    observacao: str = ""
    metodo: str
    votantes: int
    elegiveis: int


class DecisaoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conta_id: UUID
    titulo: str
    descricao: str
    valor_em_disputa: Decimal | None = None
    situacao: str
    proposta_por: UUID
    data_proposicao: datetime.datetime
    data_limite: datetime.datetime
    data_efetivacao: datetime.datetime | None = None
    opcao_vencedora_id: UUID | None = None
    voto_anonimo: bool = False
    posso_votar: bool = Field(
        default=False,
        description=(
            "Se QUEM PEDIU tem direito a voto nesta decisão, segundo a "
            "regra dela. Vem do servidor porque é ele que conhece a regra."
        ),
    )
    opcoes: list[OpcaoRead] = Field(default_factory=list)
