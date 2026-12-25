"""categoria de lancamento

Em que o dinheiro entra ou sai. Mesmo arranjo de REGRA_DECISAO: conta_id
nulo é predefinição do sistema, servida a todas as contas; com conta,
pertence àquela conta.

O índice parcial não é redundante com o UNIQUE(conta_id, nome): no
Postgres dois NULL não são iguais entre si, então o UNIQUE não impede duas
predefinidas com o mesmo nome. O índice fecha exatamente esse caso.

TRANSACAO.categoria_id nasce nulo e continua podendo ser nulo: extrato
importado chega sem categoria, e classificar depois é o fluxo normal.

Revision ID: c9d4e7a1b620
Revises: f5b2c81d7e43
Create Date: 2026-09-24 21:10:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9d4e7a1b620"
down_revision: Union[str, Sequence[str], None] = "f5b2c81d7e43"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "CATEGORIA",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=True),
        sa.Column("nome", sa.String(length=40), nullable=False),
        sa.Column("aplica_a", sa.String(length=10), nullable=False),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conta_id", "nome", name="CATEGORIA_conta_nome_uq"),
    )
    op.create_index("ix_CATEGORIA_conta_id", "CATEGORIA", ["conta_id"])
    op.create_index(
        "ix_CATEGORIA_predefinida_unica",
        "CATEGORIA",
        ["nome"],
        unique=True,
        postgresql_where=sa.text("conta_id IS NULL"),
    )

    op.add_column(
        "TRANSACAO", sa.Column("categoria_id", sa.Uuid(), nullable=True)
    )
    op.create_index(
        "ix_TRANSACAO_categoria_id", "TRANSACAO", ["categoria_id"]
    )
    op.create_foreign_key(
        "TRANSACAO_categoria_id_fkey",
        "TRANSACAO",
        "CATEGORIA",
        ["categoria_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "TRANSACAO_categoria_id_fkey", "TRANSACAO", type_="foreignkey"
    )
    op.drop_index("ix_TRANSACAO_categoria_id", table_name="TRANSACAO")
    op.drop_column("TRANSACAO", "categoria_id")

    op.drop_index("ix_CATEGORIA_predefinida_unica", table_name="CATEGORIA")
    op.drop_index("ix_CATEGORIA_conta_id", table_name="CATEGORIA")
    op.drop_table("CATEGORIA")
