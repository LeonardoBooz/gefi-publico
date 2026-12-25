"""anexos de decisões e projetos

Imagens, links, vídeos e conteúdo incorporado.

Revision ID: a8d4e6f1c935
Revises: f7c3a9e2b614
Create Date: 2026-12-11 00:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a8d4e6f1c935"
down_revision: Union[str, None] = "f7c3a9e2b614"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ANEXO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("decisao_id", sa.Uuid(), nullable=True),
        sa.Column("projeto_id", sa.Uuid(), nullable=True),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("titulo", sa.String(length=150), nullable=False),
        sa.Column("url", sa.String(length=2000), nullable=True),
        sa.Column("arquivo", sa.String(length=64), nullable=True),
        sa.Column("adicionado_por", sa.Uuid(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("(decisao_id IS NULL) <> (projeto_id IS NULL)", name="ANEXO_um_dono_ck"),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"]),
        sa.ForeignKeyConstraint(["decisao_id"], ["DECISAO.id"]),
        sa.ForeignKeyConstraint(["projeto_id"], ["PROJETO.id"]),
        sa.ForeignKeyConstraint(["adicionado_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ANEXO_conta_id", "ANEXO", ["conta_id"])
    op.create_index("ix_ANEXO_decisao_id", "ANEXO", ["decisao_id"])
    op.create_index("ix_ANEXO_projeto_id", "ANEXO", ["projeto_id"])


def downgrade() -> None:
    op.drop_index("ix_ANEXO_projeto_id", table_name="ANEXO")
    op.drop_index("ix_ANEXO_decisao_id", table_name="ANEXO")
    op.drop_index("ix_ANEXO_conta_id", table_name="ANEXO")
    op.drop_table("ANEXO")
