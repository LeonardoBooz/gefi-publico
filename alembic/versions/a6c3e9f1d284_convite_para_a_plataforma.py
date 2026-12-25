"""convite para a plataforma: quem trouxe quem, visitas ao link e ranking

Revision ID: a6c3e9f1d284
Revises: f2b8d4e6a913
Create Date: 2026-12-13 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a6c3e9f1d284"
down_revision: Union[str, None] = "f2b8d4e6a913"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("USUARIO", sa.Column("convidado_por", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "USUARIO_convidado_por_fkey", "USUARIO", "USUARIO", ["convidado_por"], ["id"], ondelete="SET NULL"
    )
    op.create_index(op.f("ix_USUARIO_convidado_por"), "USUARIO", ["convidado_por"])
    op.add_column(
        "USUARIO", sa.Column("ranking_convites", sa.Boolean(), nullable=False, server_default="false")
    )
    op.create_table(
        "VISITA_CONVITE",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dono_id", sa.Uuid(), nullable=False),
        sa.Column("chave", sa.String(length=64), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["dono_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dono_id", "chave", name="VISITA_CONVITE_dono_chave_uq"),
    )
    op.create_index(op.f("ix_VISITA_CONVITE_dono_id"), "VISITA_CONVITE", ["dono_id"])


def downgrade() -> None:
    op.drop_table("VISITA_CONVITE")
    op.drop_column("USUARIO", "ranking_convites")
    op.drop_index(op.f("ix_USUARIO_convidado_por"), table_name="USUARIO")
    op.drop_constraint("USUARIO_convidado_por_fkey", "USUARIO", type_="foreignkey")
    op.drop_column("USUARIO", "convidado_por")
