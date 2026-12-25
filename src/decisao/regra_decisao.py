from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

QUEM_VOTA = Literal["todos", "administradores"]
METODO = Literal["primeira_escolha", "borda", "eliminacao_sucessiva", "condorcet"]
TIPO = Literal["maioria_simples", "unanimidade", "quorum_minimo", "qualquer_um"]
AO_VENCER_PRAZO = Literal["rejeita", "maioria_dos_votantes", "mantem_aberta"]


class RegraBase(BaseModel):
    descricao: str = Field(min_length=2, max_length=50)
    quem_vota: QUEM_VOTA = Field(
        default="todos", description="Quem tem direito a voto"
    )
    metodo_apuracao: METODO = Field(
        default="borda", description="Como se encontra a opção vencedora"
    )
    tipo: TIPO = Field(
        default="maioria_simples", description="Que condição valida o resultado"
    )
    quorum_minimo: int | None = Field(default=None, ge=1)
    ao_vencer_prazo: AO_VENCER_PRAZO = Field(
        default="rejeita", description="O que fazer quando o prazo estoura"
    )
    voto_anonimo: bool = Field(
        default=False, description="Esconde o vínculo membro -> opção"
    )

    @model_validator(mode="after")
    def quorum_so_com_o_tipo_certo(self):
        if self.tipo == "quorum_minimo" and self.quorum_minimo is None:
            raise ValueError("tipo 'quorum_minimo' exige quorum_minimo")
        return self


class RegraCreate(RegraBase):
    pass


class RegraUpdate(BaseModel):
    """Atualização parcial. Predefinições do sistema não aceitam alteração."""

    descricao: str | None = Field(default=None, min_length=2, max_length=50)
    quem_vota: QUEM_VOTA | None = None
    metodo_apuracao: METODO | None = None
    tipo: TIPO | None = None
    quorum_minimo: int | None = Field(default=None, ge=1)
    ao_vencer_prazo: AO_VENCER_PRAZO | None = None
    voto_anonimo: bool | None = None


class RegraRead(RegraBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conta_id: UUID | None = Field(
        default=None, description="Nulo em predefinição do sistema"
    )
    predefinida: bool = Field(
        default=False, description="Predefinições não podem ser alteradas"
    )
