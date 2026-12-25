"""entidades: empresas por domínio, membros, vínculo de contas e caixas da empresa

Revision ID: d5f7b9c1e306
Revises: c3e5a7b9d104
Create Date: 2026-12-13 23:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d5f7b9c1e306"
down_revision: Union[str, None] = "c3e5a7b9d104"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ENTIDADE",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("dominio", sa.String(length=253), nullable=False),
        sa.Column("codigo", sa.String(length=64), nullable=False),
        sa.Column("verificada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("criada_por", sa.Uuid(), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["criada_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dominio", name="ENTIDADE_dominio_key"),
    )
    op.create_table(
        "MEMBRO_ENTIDADE",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entidade_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("papel", sa.String(length=15), nullable=False),
        sa.Column("situacao", sa.String(length=12), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decidido_por", sa.Uuid(), nullable=True),
        sa.Column("decidido_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["entidade_id"], ["ENTIDADE.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decidido_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario_id", name="MEMBRO_ENTIDADE_usuario_uq"),
    )
    op.create_index(op.f("ix_MEMBRO_ENTIDADE_entidade_id"), "MEMBRO_ENTIDADE", ["entidade_id"])
    op.create_table(
        "VINCULO_CONTA",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("pessoal_id", sa.Uuid(), nullable=False),
        sa.Column("corporativa_id", sa.Uuid(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("pessoal_id <> corporativa_id", name="VINCULO_CONTA_distintas_ck"),
        sa.ForeignKeyConstraint(["pessoal_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["corporativa_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pessoal_id", "corporativa_id", name="VINCULO_CONTA_uq"),
    )
    op.create_index(op.f("ix_VINCULO_CONTA_pessoal_id"), "VINCULO_CONTA", ["pessoal_id"])
    op.create_index(op.f("ix_VINCULO_CONTA_corporativa_id"), "VINCULO_CONTA", ["corporativa_id"])
    op.add_column("CONTA", sa.Column("entidade_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("CONTA_entidade_id_fkey", "CONTA", "ENTIDADE", ["entidade_id"], ["id"], ondelete="SET NULL")
    op.create_index(op.f("ix_CONTA_entidade_id"), "CONTA", ["entidade_id"])
    op.create_table(
        "CHAVE_API",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entidade_id", sa.Uuid(), nullable=False),
        sa.Column("nome", sa.String(length=60), nullable=False),
        sa.Column("prefixo", sa.String(length=16), nullable=False),
        sa.Column("chave_hash", sa.String(length=64), nullable=False),
        sa.Column("escopos", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("criada_por", sa.Uuid(), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ultimo_uso_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revogada_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["entidade_id"], ["ENTIDADE.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["criada_por"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chave_hash", name="CHAVE_API_chave_hash_key"),
    )
    op.create_index(op.f("ix_CHAVE_API_entidade_id"), "CHAVE_API", ["entidade_id"])
    op.create_table(
        "ENVIO_API",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entidade_id", sa.Uuid(), nullable=False),
        sa.Column("idempotencia", sa.String(length=100), nullable=False),
        sa.Column("transacao_id", sa.Uuid(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["entidade_id"], ["ENTIDADE.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transacao_id"], ["TRANSACAO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entidade_id", "idempotencia", name="ENVIO_API_uq"),
    )
    op.add_column("SESSAO", sa.Column("veio_de", sa.Uuid(), nullable=True))
    op.create_foreign_key("SESSAO_veio_de_fkey", "SESSAO", "USUARIO", ["veio_de"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("SESSAO_veio_de_fkey", "SESSAO", type_="foreignkey")
    op.drop_column("SESSAO", "veio_de")
    op.drop_index(op.f("ix_CONTA_entidade_id"), table_name="CONTA")
    op.drop_constraint("CONTA_entidade_id_fkey", "CONTA", type_="foreignkey")
    op.drop_column("CONTA", "entidade_id")
    op.drop_table("ENVIO_API")
    op.drop_table("CHAVE_API")
    op.drop_table("VINCULO_CONTA")
    op.drop_table("MEMBRO_ENTIDADE")
    op.drop_table("ENTIDADE")
