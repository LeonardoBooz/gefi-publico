"""comentários e reações em lançamentos, decisões e projetos

Revision ID: e4a7c2d9b351
Revises: d2b6f9a4e713
Create Date: 2026-12-13 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e4a7c2d9b351"
down_revision: Union[str, None] = "d2b6f9a4e713"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _alvos(com_comentario: bool) -> list:
    colunas = [
        sa.Column("transacao_id", sa.Uuid(), nullable=True),
        sa.Column("decisao_id", sa.Uuid(), nullable=True),
        sa.Column("projeto_id", sa.Uuid(), nullable=True),
    ]
    chaves = [
        sa.ForeignKeyConstraint(["transacao_id"], ["TRANSACAO.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decisao_id"], ["DECISAO.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["projeto_id"], ["PROJETO.id"], ondelete="CASCADE"),
    ]
    if com_comentario:
        colunas.append(sa.Column("comentario_id", sa.Uuid(), nullable=True))
        chaves.append(sa.ForeignKeyConstraint(["comentario_id"], ["COMENTARIO.id"], ondelete="CASCADE"))
    return colunas + chaves


def upgrade() -> None:
    op.create_table(
        "COMENTARIO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("autor_id", sa.Uuid(), nullable=False),
        sa.Column("texto", sa.String(length=1000), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("editado_em", sa.DateTime(timezone=True), nullable=True),
        *_alvos(False),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["autor_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "(transacao_id IS NOT NULL)::int + (decisao_id IS NOT NULL)::int"
            " + (projeto_id IS NOT NULL)::int = 1",
            name="COMENTARIO_um_alvo_ck",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for coluna in ("conta_id", "transacao_id", "decisao_id", "projeto_id"):
        op.create_index(op.f(f"ix_COMENTARIO_{coluna}"), "COMENTARIO", [coluna])

    op.create_table(
        "REACAO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("emoji", sa.String(length=8), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        *_alvos(True),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "(transacao_id IS NOT NULL)::int + (decisao_id IS NOT NULL)::int"
            " + (projeto_id IS NOT NULL)::int + (comentario_id IS NOT NULL)::int = 1",
            name="REACAO_um_alvo_ck",
        ),
        sa.UniqueConstraint(
            "usuario_id", "emoji", "transacao_id", "decisao_id", "projeto_id", "comentario_id",
            name="REACAO_unica_uq", postgresql_nulls_not_distinct=True,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for coluna in ("conta_id", "transacao_id", "decisao_id", "projeto_id", "comentario_id"):
        op.create_index(op.f(f"ix_REACAO_{coluna}"), "REACAO", [coluna])


def downgrade() -> None:
    op.drop_table("REACAO")
    op.drop_table("COMENTARIO")
