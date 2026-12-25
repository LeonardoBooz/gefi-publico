"""convite para entrar numa conta

Entrar numa conta compartilhada deixa de ser algo que acontece COM alguém:
o vínculo em MEMBROS passa a nascer só quando o convidado aceita.

O índice parcial é o que impede dois convites pendentes para o mesmo par —
reenviar deve atualizar o que existe, não empilhar notificações. Parcial e
não total porque, depois de recusar, a pessoa pode ser convidada de novo.

Revision ID: f5b2c81d7e43
Revises: a3e1c7d5f208
Create Date: 2026-09-23 01:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f5b2c81d7e43"
down_revision: Union[str, Sequence[str], None] = "a3e1c7d5f208"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "CONVITE",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("convidado", sa.Uuid(), nullable=False),
        sa.Column("convidou", sa.Uuid(), nullable=False),
        sa.Column("situacao", sa.String(length=20), nullable=False),
        sa.Column("decisor", sa.Boolean(), nullable=False),
        sa.Column("pode_creditar", sa.Boolean(), nullable=False),
        sa.Column("pode_debitar", sa.Boolean(), nullable=False),
        sa.Column("mensagem", sa.String(length=200), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("respondido_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"]),
        sa.ForeignKeyConstraint(["convidado"], ["USUARIO.id"]),
        sa.ForeignKeyConstraint(["convidou"], ["USUARIO.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_CONVITE_conta_id", "CONVITE", ["conta_id"])
    op.create_index("ix_CONVITE_convidado", "CONVITE", ["convidado"])
    op.create_index(
        "ix_CONVITE_pendente_unico",
        "CONVITE",
        ["conta_id", "convidado"],
        unique=True,
        postgresql_where=sa.text("situacao = 'pendente'"),
    )


def downgrade() -> None:
    op.drop_index("ix_CONVITE_pendente_unico", table_name="CONVITE")
    op.drop_index("ix_CONVITE_convidado", table_name="CONVITE")
    op.drop_index("ix_CONVITE_conta_id", table_name="CONVITE")
    op.drop_table("CONVITE")
