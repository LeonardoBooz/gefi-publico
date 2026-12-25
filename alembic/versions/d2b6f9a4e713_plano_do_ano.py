"""plano do ano por categoria

Revision ID: d2b6f9a4e713
Revises: c5a1e7d3f286
Create Date: 2026-12-12 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d2b6f9a4e713"
down_revision: Union[str, None] = "c5a1e7d3f286"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "PLANO_CATEGORIA",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("categoria_id", sa.Uuid(), nullable=False),
        sa.Column("ano", sa.Integer(), nullable=False),
        sa.Column("valor", sa.Numeric(15, 2), nullable=False),
        sa.Column("definido_por", sa.Uuid(), nullable=True),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("aviso", sa.String(length=10), nullable=False, server_default=""),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["categoria_id"], ["CATEGORIA.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["definido_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conta_id", "categoria_id", "ano", name="PLANO_CATEGORIA_conta_categoria_ano_uq"),
    )
    op.create_index(op.f("ix_PLANO_CATEGORIA_conta_id"), "PLANO_CATEGORIA", ["conta_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_PLANO_CATEGORIA_conta_id"), table_name="PLANO_CATEGORIA")
    op.drop_table("PLANO_CATEGORIA")
