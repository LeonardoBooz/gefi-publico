"""cofre: arquivos cifrados de ponta a ponta

Revision ID: f4d9a2c6b851
Revises: e8b3c5f1a627
Create Date: 2026-12-11 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f4d9a2c6b851"
down_revision: Union[str, None] = "e8b3c5f1a627"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("ANEXO", sa.Column("cifrado", sa.LargeBinary(), nullable=True))
    op.add_column("ANEXO", sa.Column("iv", sa.String(length=24), nullable=True))
    op.add_column("ANEXO", sa.Column("mime", sa.String(length=40), nullable=True))
    op.create_table(
        "CHAVE_USUARIO",
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("publica", sa.Text(), nullable=False),
        sa.Column("privada_frase", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("privada_recuperacao", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("usuario_id"),
    )
    op.create_table(
        "ANEXO_CHAVE",
        sa.Column("anexo_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("chave", sa.Text(), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["anexo_id"], ["ANEXO.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("anexo_id", "usuario_id"),
    )
    op.create_index(op.f("ix_ANEXO_CHAVE_usuario_id"), "ANEXO_CHAVE", ["usuario_id"])


def downgrade() -> None:
    # Arquivos cifrados não voltam a ser legíveis pelo servidor: saem.
    op.execute('DELETE FROM "ANEXO" WHERE cifrado IS NOT NULL')
    op.drop_index(op.f("ix_ANEXO_CHAVE_usuario_id"), table_name="ANEXO_CHAVE")
    op.drop_table("ANEXO_CHAVE")
    op.drop_table("CHAVE_USUARIO")
    op.drop_column("ANEXO", "mime")
    op.drop_column("ANEXO", "iv")
    op.drop_column("ANEXO", "cifrado")
