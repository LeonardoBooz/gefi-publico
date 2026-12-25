"""notificações: sino, preferências e inscrições de push

Revision ID: c5a1e7d3f286
Revises: b3d8f1e6a924
Create Date: 2026-12-11 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c5a1e7d3f286"
down_revision: Union[str, None] = "b3d8f1e6a924"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "USUARIO",
        sa.Column("notificar_email", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "USUARIO",
        sa.Column("notificar_dispositivo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.create_table(
        "NOTIFICACAO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=True),
        sa.Column("tipo", sa.String(length=40), nullable=False),
        sa.Column("titulo", sa.String(length=150), nullable=False),
        sa.Column("texto", sa.String(length=500), nullable=False),
        sa.Column("link", sa.String(length=300), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lida_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_NOTIFICACAO_usuario_criada", "NOTIFICACAO", ["usuario_id", "criada_em"])
    op.create_index(op.f("ix_NOTIFICACAO_conta_id"), "NOTIFICACAO", ["conta_id"])
    op.create_table(
        "INSCRICAO_PUSH",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint", sa.String(length=1000), nullable=False),
        sa.Column("p256dh", sa.String(length=200), nullable=False),
        sa.Column("auth", sa.String(length=100), nullable=False),
        sa.Column("aparelho", sa.String(length=120), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("endpoint"),
    )
    op.create_index(op.f("ix_INSCRICAO_PUSH_usuario_id"), "INSCRICAO_PUSH", ["usuario_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_INSCRICAO_PUSH_usuario_id"), table_name="INSCRICAO_PUSH")
    op.drop_table("INSCRICAO_PUSH")
    op.drop_index(op.f("ix_NOTIFICACAO_conta_id"), table_name="NOTIFICACAO")
    op.drop_index("ix_NOTIFICACAO_usuario_criada", table_name="NOTIFICACAO")
    op.drop_table("NOTIFICACAO")
    op.drop_column("USUARIO", "notificar_dispositivo")
    op.drop_column("USUARIO", "notificar_email")
