import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from src.depositos.esquemas import limpar_textos

REPETICAO = Literal["nenhuma", "semanal", "mensal", "anual"]
ANTECEDENCIA_MAXIMA = 365
TAREFAS_POR_ALERTA = 15


def _antecedencias(valor: list[int]) -> list[int]:
    if any(d < 0 or d > ANTECEDENCIA_MAXIMA for d in valor):
        raise ValueError(f"Antecedência entre 0 e {ANTECEDENCIA_MAXIMA} dias")
    return sorted(set(valor), reverse=True)


def _tarefas(valor: list[str]) -> list[str]:
    limpas = [" ".join(t.split()) for t in valor]
    if any(len(t) > 80 for t in limpas):
        raise ValueError("Cada tarefa tem até 80 caracteres")
    return list(dict.fromkeys(t for t in limpas if t))


class ModeloDeAlerta(BaseModel):
    chave: str
    titulo: str
    icone: str
    descricao: str
    repeticao: REPETICAO
    antecedencias: list[int]
    tarefas: list[str]
    textos: list[str]
    pede_valor: bool
    pede_textos: bool


class TarefaRead(BaseModel):
    texto: str
    feito: bool


class AlertaCreate(BaseModel):
    conta_id: UUID | None = Field(default=None, description="Sem ela: a conta pessoal.")
    modelo: str = Field(default="personalizado", max_length=30)
    titulo: str = Field(min_length=1, max_length=80)
    descricao: str = Field(default="", max_length=500)
    icone: str = Field(default="sino", max_length=30)
    data: datetime.date
    repeticao: REPETICAO = "nenhuma"
    antecedencias: list[int] = Field(default_factory=lambda: [7, 1, 0], max_length=8)
    valor: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=2)
    textos: list[str] = Field(default_factory=list, max_length=10)
    tarefas: list[str] = Field(default_factory=list, max_length=TAREFAS_POR_ALERTA)

    _v_antecedencias = field_validator("antecedencias")(lambda cls, v: _antecedencias(v))
    _v_textos = field_validator("textos")(lambda cls, v: limpar_textos(v))
    _v_tarefas = field_validator("tarefas")(lambda cls, v: _tarefas(v))

    @field_validator("titulo")
    @classmethod
    def _titulo(cls, valor: str) -> str:
        valor = " ".join(valor.split())
        if not valor:
            raise ValueError("Dê um nome ao alerta")
        return valor


class AlertaUpdate(BaseModel):
    titulo: str | None = Field(default=None, min_length=1, max_length=80)
    descricao: str | None = Field(default=None, max_length=500)
    icone: str | None = Field(default=None, max_length=30)
    data: datetime.date | None = None
    repeticao: REPETICAO | None = None
    antecedencias: list[int] | None = Field(default=None, max_length=8)
    valor: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=2)
    textos: list[str] | None = Field(default=None, max_length=10)
    tarefas: list[str] | None = Field(default=None, max_length=TAREFAS_POR_ALERTA)
    ativo: bool | None = None

    _v_antecedencias = field_validator("antecedencias")(lambda cls, v: None if v is None else _antecedencias(v))
    _v_textos = field_validator("textos")(lambda cls, v: None if v is None else limpar_textos(v))
    _v_tarefas = field_validator("tarefas")(lambda cls, v: None if v is None else _tarefas(v))


class TarefaUpdate(BaseModel):
    feito: bool


class PagamentoDoAlerta(BaseModel):
    ocorrencia: datetime.date
    situacao: Literal["pago", "atrasado", "aguardando"]
    transacao_id: UUID | None = None
    descricao: str | None = None
    valor: Decimal | None = None


class AlertaRead(BaseModel):
    id: UUID
    conta_id: UUID
    conta_nome: str
    conta_tipo: str
    modelo: str
    titulo: str
    descricao: str
    icone: str
    data: datetime.date
    repeticao: REPETICAO
    antecedencias: list[int]
    valor: Decimal | None
    textos: list[str]
    tarefas: list[TarefaRead]
    ativo: bool
    proxima: datetime.date | None = Field(description="Próxima ocorrência; nula se já passou e não repete.")
    dias: int | None = Field(description="Dias até a próxima ocorrência.")
    projeto_id: UUID | None
    projeto_nome: str | None
    reservado: Decimal | None = Field(description="O que já está guardado no projeto.")
    por_mes: Decimal | None = Field(description="Quanto guardar por mês para chegar ao valor até a data.")
    pagamento: PagamentoDoAlerta | None = Field(description="Só em alerta com textos do extrato.")
    google_agenda: str = Field(description="Link que abre o evento preenchido no Google Agenda.")
    meu: bool
    pode_editar: bool


class PrepararCreate(BaseModel):
    valor: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=2)


class AgendaRead(BaseModel):
    ativa: bool
    url: str | None = Field(default=None, description="Só na criação: o endereço secreto não é guardado.")
