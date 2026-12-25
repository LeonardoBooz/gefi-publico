"""foto de perfil

Guarda o NOME do arquivo, não a imagem. O usuário é carregado a cada
requisição autenticada; um blob nesta tabela entraria em todas elas.

Revision ID: a3e1c7d5f208
Revises: d7f2b90c4a15
Create Date: 2026-09-23 00:40:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a3e1c7d5f208"
down_revision: Union[str, Sequence[str], None] = "d7f2b90c4a15"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "USUARIO", sa.Column("foto", sa.String(length=64), nullable=True)
    )


def downgrade() -> None:
    # Os arquivos em var/fotos ficam órfãos de propósito: apagá-los aqui
    # tornaria o downgrade destrutivo e irreversível.
    op.drop_column("USUARIO", "foto")
