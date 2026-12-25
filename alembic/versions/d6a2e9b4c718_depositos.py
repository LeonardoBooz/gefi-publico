"""depósitos de valor

Revision ID: d6a2e9b4c718
Revises: c3f8a1d6e925
Create Date: 2026-12-10 17:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d6a2e9b4c718"
down_revision: Union[str, None] = "c3f8a1d6e925"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "DEPOSITO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("nome", sa.String(length=50), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("instituicao", sa.String(length=50), nullable=False),
        sa.Column("reconhecer", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("criado_por", sa.Uuid(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("encerrado_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"]),
        sa.ForeignKeyConstraint(["criado_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_DEPOSITO_conta_id"), "DEPOSITO", ["conta_id"])
    op.create_table(
        "MOVIMENTO_DEPOSITO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("deposito_id", sa.Uuid(), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("valor", sa.Numeric(15, 2), nullable=False),
        sa.Column("data", sa.DateTime(timezone=True), nullable=False),
        sa.Column("transacao_id", sa.Uuid(), nullable=True),
        sa.Column("observacao", sa.String(length=200), nullable=False),
        sa.Column("criado_por", sa.Uuid(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(tipo = 'atualizacao') = (transacao_id IS NULL)", name="MOVIMENTO_DEPOSITO_origem_ck"
        ),
        sa.ForeignKeyConstraint(["deposito_id"], ["DEPOSITO.id"]),
        sa.ForeignKeyConstraint(["transacao_id"], ["TRANSACAO.id"]),
        sa.ForeignKeyConstraint(["criado_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transacao_id"),
    )
    op.create_index(op.f("ix_MOVIMENTO_DEPOSITO_deposito_id"), "MOVIMENTO_DEPOSITO", ["deposito_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_MOVIMENTO_DEPOSITO_deposito_id"), table_name="MOVIMENTO_DEPOSITO")
    op.drop_table("MOVIMENTO_DEPOSITO")
    op.drop_index(op.f("ix_DEPOSITO_conta_id"), table_name="DEPOSITO")
    op.drop_table("DEPOSITO")
