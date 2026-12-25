from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

APLICA_A = Literal["debito", "credito", "ambas"]

# Os ícones desenhados (frontend/src/categorias/IconesCategoria.tsx), cada
# um com a sua animação. A lista é a mesma nos dois lados.
ICONES = (
    "etiqueta", "talheres", "maca", "carrinho", "moto", "cafe", "casa", "chave",
    "raio", "wifi", "onibus", "carro", "bomba", "estacionamento", "coracao",
    "pilula", "haltere", "livro", "joystick", "play", "aviao", "sacola",
    "camiseta", "pata", "assinatura", "recibo", "moedas", "maleta", "grafico",
    "retorno", "presente", "setas", "loja", "cofrinho", "estrela",
)
ICONE = Literal[ICONES]  # type: ignore[valid-type]

CAMPO_NOME = Field(
    min_length=2,
    max_length=40,
    description="Como a categoria aparece nas listas e nos relatórios",
)

CAMPO_APLICA_A = Field(
    default="debito",
    description=(
        "A que lado do extrato a categoria serve. 'Salário' só faz sentido "
        "em entrada, 'Mercado' só em saída, 'Transferência' nos dois."
    ),
)


class CategoriaCreate(BaseModel):
    nome: str = CAMPO_NOME
    aplica_a: APLICA_A = CAMPO_APLICA_A
    icone: ICONE = "etiqueta"


class CategoriaUpdate(BaseModel):
    """Atualização parcial. Predefinições do sistema não aceitam alteração."""

    nome: str | None = Field(default=None, min_length=2, max_length=40)
    aplica_a: APLICA_A | None = None
    icone: ICONE | None = None


class CategoriaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nome: str
    aplica_a: str
    icone: str = "etiqueta"
    conta_id: UUID | None = Field(
        default=None, description="Nulo em predefinição do sistema"
    )
    predefinida: bool = Field(
        default=False, description="Predefinições não podem ser alteradas"
    )
