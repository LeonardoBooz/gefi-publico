"""arquivo importado

Hash dos arquivos de extrato já importados, único por usuário: reenviar o
mesmo arquivo é recusado antes de ler uma linha. A duplicação entre
arquivos diferentes (períodos sobrepostos) continua com a impressão
digital de cada linha, em TRANSACAO.identificador_externo.

Revision ID: b8e2f4a6c913
Revises: c9d4e7a1b620
Create Date: 2026-12-09 19:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b8e2f4a6c913"
down_revision: Union[str, Sequence[str], None] = "c9d4e7a1b620"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ARQUIVO_IMPORTADO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("conta_id", sa.Uuid(), nullable=False),
        sa.Column("hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("nome_arquivo", sa.String(length=255), nullable=False),
        sa.Column("banco", sa.String(length=20), nullable=False),
        sa.Column("formato", sa.String(length=10), nullable=False),
        sa.Column("importado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("linhas_importadas", sa.Integer(), nullable=False),
        sa.Column("linhas_ignoradas", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"]),
        sa.ForeignKeyConstraint(["conta_id"], ["CONTA.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "usuario_id", "hash_sha256", name="ARQUIVO_IMPORTADO_usuario_hash_uq"
        ),
    )
    op.create_index(
        "ix_ARQUIVO_IMPORTADO_conta_id", "ARQUIVO_IMPORTADO", ["conta_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_ARQUIVO_IMPORTADO_conta_id", table_name="ARQUIVO_IMPORTADO")
    op.drop_table("ARQUIVO_IMPORTADO")
