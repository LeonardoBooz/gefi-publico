"""assistente: conversas com o Gefi e insights dispensados

Base da interação com o Gefi (ver src/inteligencia): conversas guardadas,
com as mensagens de cada lado, e a lista de insights que cada pessoa
dispensou. Os insights em si são calculados na hora, não guardados.

Revision ID: c2e8a4f6b913
Revises: b4f1c7e9d230
Create Date: 2026-12-10 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c2e8a4f6b913"
down_revision: Union[str, None] = "b4f1c7e9d230"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "CONVERSA",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), sa.ForeignKey("USUARIO.id"), nullable=False),
        sa.Column("conta_id", sa.Uuid(), sa.ForeignKey("CONTA.id"), nullable=True),
        sa.Column("titulo", sa.String(100), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_CONVERSA_usuario_id", "CONVERSA", ["usuario_id"])
    op.create_table(
        "MENSAGEM",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversa_id", sa.Uuid(), sa.ForeignKey("CONVERSA.id"), nullable=False),
        sa.Column("autor", sa.String(10), nullable=False),
        sa.Column("texto", sa.String(4000), nullable=False),
        sa.Column("provedor", sa.String(30), nullable=True),
        sa.Column("extras", postgresql.JSONB(), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_MENSAGEM_conversa_id", "MENSAGEM", ["conversa_id"])
    op.create_table(
        "INSIGHT_DISPENSADO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), sa.ForeignKey("USUARIO.id"), nullable=False),
        sa.Column("chave", sa.String(200), nullable=False),
        sa.Column("dispensado_em", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario_id", "chave", name="uq_insight_dispensado"),
    )
    op.create_index("ix_INSIGHT_DISPENSADO_usuario_id", "INSIGHT_DISPENSADO", ["usuario_id"])


def downgrade() -> None:
    op.drop_table("INSIGHT_DISPENSADO")
    op.drop_table("MENSAGEM")
    op.drop_table("CONVERSA")
