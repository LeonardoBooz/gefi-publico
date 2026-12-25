"""categorizar: ícone da categoria e quem categorizou

Revision ID: b3d8f1e6a924
Revises: a7e4c2d9b3f1
Create Date: 2026-12-11 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b3d8f1e6a924"
down_revision: Union[str, None] = "a7e4c2d9b3f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "CATEGORIA",
        sa.Column("icone", sa.String(length=30), nullable=False, server_default="etiqueta"),
    )
    op.add_column("TRANSACAO", sa.Column("categorizada_por", sa.Uuid(), nullable=True))
    op.add_column(
        "TRANSACAO", sa.Column("categorizada_em", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        "TRANSACAO_categorizada_por_fkey", "TRANSACAO", "USUARIO",
        ["categorizada_por"], ["id"], ondelete="SET NULL",
    )
    op.create_index(op.f("ix_TRANSACAO_categorizada_por"), "TRANSACAO", ["categorizada_por"])
    # Os ícones das predefinidas o bootstrap acerta a cada subida
    # (semear_predefinidas); as próprias das contas começam na etiqueta.


def downgrade() -> None:
    op.drop_index(op.f("ix_TRANSACAO_categorizada_por"), table_name="TRANSACAO")
    op.drop_constraint("TRANSACAO_categorizada_por_fkey", "TRANSACAO", type_="foreignkey")
    op.drop_column("TRANSACAO", "categorizada_em")
    op.drop_column("TRANSACAO", "categorizada_por")
    op.drop_column("CATEGORIA", "icone")
