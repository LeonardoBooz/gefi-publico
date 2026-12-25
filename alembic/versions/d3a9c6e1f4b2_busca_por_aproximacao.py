"""busca por aproximacao

USUARIO.busca guarda apelido e nome sem acento e em minúsculas, para a
busca por aproximação; USUARIO.pesquisavel é a opção "não quero ser
encontrado". A coluna derivada é preenchida aqui para quem já existe, com a
mesma função que o ORM usa a cada gravação.

Revision ID: d3a9c6e1f4b2
Revises: b8e2f4a6c913
Create Date: 2026-12-09 22:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from src.texto import dobrar

revision: str = "d3a9c6e1f4b2"
down_revision: Union[str, Sequence[str], None] = "b8e2f4a6c913"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "USUARIO",
        sa.Column("pesquisavel", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "USUARIO",
        sa.Column("busca", sa.String(length=260), nullable=False, server_default=""),
    )

    conexao = op.get_bind()
    usuarios = conexao.execute(
        sa.text('SELECT id, apelido, nome, meio_nome, ultimo_nome FROM "USUARIO"')
    ).all()
    for u in usuarios:
        texto = " ".join(p for p in (u.apelido, u.nome, u.meio_nome, u.ultimo_nome) if p)
        conexao.execute(
            sa.text('UPDATE "USUARIO" SET busca = :busca WHERE id = :id'),
            {"busca": dobrar(texto), "id": u.id},
        )


def downgrade() -> None:
    op.drop_column("USUARIO", "busca")
    op.drop_column("USUARIO", "pesquisavel")
