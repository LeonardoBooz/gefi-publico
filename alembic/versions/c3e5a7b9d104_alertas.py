"""alertas: datas que importam, com avisos, dinheiro a preparar e agenda

Revision ID: c3e5a7b9d104
Revises: b7d1f3a5c802
Create Date: 2026-12-13 21:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3e5a7b9d104"
down_revision: Union[str, None] = "b7d1f3a5c802"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("USUARIO", sa.Column("agenda_hash", sa.String(length=64), nullable=True))
    op.create_unique_constraint("USUARIO_agenda_hash_key", "USUARIO", ["agenda_hash"])
    op.create_table(
        "ALERTA",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("criado_por", sa.Uuid(), nullable=True),
        sa.Column("modelo", sa.String(length=30), nullable=False),
        sa.Column("titulo", sa.String(length=80), nullable=False),
        sa.Column("descricao", sa.String(length=500), nullable=False),
        sa.Column("icone", sa.String(length=30), nullable=False),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("repeticao", sa.String(length=10), nullable=False),
        sa.Column("antecedencias", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("valor", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("projeto_id", sa.Uuid(), nullable=True),
        sa.Column("textos", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("tarefas", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("tarefas_de", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["criado_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["projeto_id"], ["PROJETO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ALERTA_conta_id"), "ALERTA", ["conta_id"])
    op.create_index(op.f("ix_ALERTA_criado_por"), "ALERTA", ["criado_por"])
    op.create_table(
        "ALERTA_DISPARO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alerta_id", sa.Uuid(), nullable=False),
        sa.Column("ocorrencia", sa.Date(), nullable=False),
        sa.Column("chave", sa.String(length=20), nullable=False),
        sa.Column("transacao_id", sa.Uuid(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alerta_id"], ["ALERTA.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transacao_id"], ["TRANSACAO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("alerta_id", "ocorrencia", "chave", name="ALERTA_DISPARO_uq"),
    )
    op.create_index(op.f("ix_ALERTA_DISPARO_alerta_id"), "ALERTA_DISPARO", ["alerta_id"])


def downgrade() -> None:
    op.drop_table("ALERTA_DISPARO")
    op.drop_table("ALERTA")
    op.drop_constraint("USUARIO_agenda_hash_key", "USUARIO", type_="unique")
    op.drop_column("USUARIO", "agenda_hash")
