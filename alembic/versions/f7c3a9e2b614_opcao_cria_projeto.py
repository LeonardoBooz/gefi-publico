"""opção de decisão que cria projeto

Ao vencer, a opção pode criar um projeto novo (com o título dela) e
reservar o valor nele, além de apontar um projeto existente ou ser avulsa.

Revision ID: f7c3a9e2b614
Revises: e3b9d1a7f428
Create Date: 2026-12-10 23:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f7c3a9e2b614"
down_revision: Union[str, None] = "e3b9d1a7f428"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "OPCAO_DECISAO",
        sa.Column("cria_projeto", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column("OPCAO_DECISAO", sa.Column("projeto_alvo", sa.Numeric(15, 5), nullable=True))


def downgrade() -> None:
    op.drop_column("OPCAO_DECISAO", "projeto_alvo")
    op.drop_column("OPCAO_DECISAO", "cria_projeto")
