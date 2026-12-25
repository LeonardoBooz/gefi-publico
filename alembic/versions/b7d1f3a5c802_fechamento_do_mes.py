"""fechamento do mês: o marco e a nota de cada mês fechado

Revision ID: b7d1f3a5c802
Revises: a6c3e9f1d284
Create Date: 2026-12-13 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7d1f3a5c802"
down_revision: Union[str, None] = "a6c3e9f1d284"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "FECHAMENTO_MES",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("competencia", sa.Date(), nullable=False),
        sa.Column("nota", sa.String(length=500), nullable=False),
        sa.Column("fechado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario_id", "competencia", name="FECHAMENTO_MES_usuario_competencia_uq"),
    )
    op.create_index(op.f("ix_FECHAMENTO_MES_usuario_id"), "FECHAMENTO_MES", ["usuario_id"])


def downgrade() -> None:
    op.drop_table("FECHAMENTO_MES")
