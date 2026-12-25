"""contribuicao: mensalidade do caixa, declarada e conferida

Configuração na CONTA (valor, dia de vencimento, mês de início), o primeiro
mês de cada pessoa no vínculo e no convite (`contribui_desde`), e duas
tabelas: CONTRIBUICAO (o que cada um deve em cada mês) e
PAGAMENTO_CONTRIBUICAO (cada pagamento declarado ou registrado).
Ver docs/redesenho-caixas.md.

Nada a converter: a contribuição nasce desligada em todo caixa.

Revision ID: a8d3e6b2c519
Revises: f7c2a9d4e816
Create Date: 2026-12-10 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a8d3e6b2c519"
down_revision: Union[str, None] = "f7c2a9d4e816"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("CONTA", sa.Column("contribuicao_valor", sa.Numeric(15, 2), nullable=True))
    op.add_column("CONTA", sa.Column("contribuicao_dia", sa.Integer(), nullable=True))
    op.add_column("CONTA", sa.Column("contribuicao_inicio", sa.Date(), nullable=True))
    op.add_column("MEMBROS", sa.Column("contribui_desde", sa.Date(), nullable=True))
    op.add_column("CONVITE", sa.Column("contribui_desde", sa.Date(), nullable=True))

    op.create_table(
        "CONTRIBUICAO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), sa.ForeignKey("CONTA.id"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), sa.ForeignKey("USUARIO.id"), nullable=False),
        sa.Column("competencia", sa.Date(), nullable=False),
        sa.Column("vencimento", sa.Date(), nullable=False),
        sa.Column("valor_devido", sa.Numeric(15, 2), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conta_id", "usuario_id", "competencia", name="uq_contribuicao_mes"),
    )
    op.create_index("ix_CONTRIBUICAO_conta_id", "CONTRIBUICAO", ["conta_id"])
    op.create_index("ix_CONTRIBUICAO_usuario_id", "CONTRIBUICAO", ["usuario_id"])

    op.create_table(
        "PAGAMENTO_CONTRIBUICAO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "contribuicao_id", sa.Uuid(), sa.ForeignKey("CONTRIBUICAO.id"), nullable=False
        ),
        sa.Column("valor_declarado", sa.Numeric(15, 2), nullable=False),
        sa.Column("valor_recebido", sa.Numeric(15, 2), nullable=True),
        sa.Column("situacao", sa.String(12), nullable=False),
        sa.Column("observacao", sa.String(200), nullable=False),
        sa.Column("declarado_por", sa.Uuid(), sa.ForeignKey("USUARIO.id"), nullable=False),
        sa.Column("declarado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("conferido_por", sa.Uuid(), sa.ForeignKey("USUARIO.id"), nullable=True),
        sa.Column("conferido_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo", sa.String(200), nullable=True),
        sa.Column("transacao_id", sa.Uuid(), sa.ForeignKey("TRANSACAO.id"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_PAGAMENTO_CONTRIBUICAO_contribuicao_id",
        "PAGAMENTO_CONTRIBUICAO",
        ["contribuicao_id"],
    )
    op.create_index(
        "ix_PAGAMENTO_CONTRIBUICAO_transacao_id",
        "PAGAMENTO_CONTRIBUICAO",
        ["transacao_id"],
    )


def downgrade() -> None:
    op.drop_table("PAGAMENTO_CONTRIBUICAO")
    op.drop_table("CONTRIBUICAO")
    op.drop_column("CONVITE", "contribui_desde")
    op.drop_column("MEMBROS", "contribui_desde")
    op.drop_column("CONTA", "contribuicao_inicio")
    op.drop_column("CONTA", "contribuicao_dia")
    op.drop_column("CONTA", "contribuicao_valor")
