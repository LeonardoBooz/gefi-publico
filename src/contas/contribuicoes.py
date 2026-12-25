"""Esquemas da contribuição mensal de um caixa."""

import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from src.contas.usuario import UsuarioPublico

SITUACAO_DO_MES = Literal["em_dia", "aguardando", "parcial", "atrasado", "a_vencer"]
SITUACAO_DO_PAGAMENTO = Literal["declarado", "confirmado", "contestado"]


class PagamentoCreate(BaseModel):
    valor: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    observacao: str = Field(default="", max_length=200)
    ja_recebido: bool = Field(
        default=False,
        description=(
            "Só a tesouraria: registra um pagamento já recebido (em dinheiro, "
            "por exemplo), que nasce confirmado. Para o pagamento de outra "
            "pessoa é sempre assim."
        ),
    )
    origem_id: UUID | None = Field(
        default=None,
        description=(
            "Só no próprio pagamento: a saída em Minhas finanças de onde o dinheiro "
            "saiu (lançada à mão ou vinda do extrato). Sem ela, o Gefi cria essa "
            "saída ao confirmar."
        ),
    )


class OrigemPossivel(BaseModel):
    """Uma saída da conta pessoal que pode ser a origem de um pagamento."""

    id: UUID
    data: datetime.datetime
    descricao: str
    valor: Decimal


class PagamentoConfirmar(BaseModel):
    valor_recebido: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=15,
        decimal_places=2,
        description="O que caiu de fato no caixa. Padrão: o valor declarado.",
    )


class PagamentoContestar(BaseModel):
    motivo: str = Field(min_length=3, max_length=200)


class PagamentoRead(BaseModel):
    id: UUID
    contribuicao_id: UUID
    competencia: datetime.date
    devedor: UsuarioPublico
    valor_declarado: Decimal
    valor_recebido: Decimal | None
    situacao: SITUACAO_DO_PAGAMENTO
    observacao: str
    declarado_por: UsuarioPublico
    declarado_em: datetime.datetime
    conferido_por: UsuarioPublico | None
    conferido_em: datetime.datetime | None
    motivo: str | None
    autoconfirmado: bool = Field(
        description="Confirmado pelo próprio devedor. Permitido, mas à vista de todos."
    )
    transacao_id: UUID | None
    comprovantes: int = Field(default=0, description="Comprovantes anexados por quem pagou.")
    origem_registrada: bool = Field(
        default=False,
        description="Há a saída correspondente na conta pessoal de quem pagou.",
    )


class ContribuicaoRead(BaseModel):
    id: UUID
    usuario: UsuarioPublico
    competencia: datetime.date
    vencimento: datetime.date
    valor_devido: Decimal
    valor_confirmado: Decimal
    falta: Decimal
    situacao: SITUACAO_DO_MES
    pagamentos: list[PagamentoRead]
