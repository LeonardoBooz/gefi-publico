"""consentimento para respostas por IA

Cada pessoa liga, por conta própria, as respostas por IA do Gefi. A data
do aceite fica registrada; nula, nada dela vai para o provedor de IA.

Revision ID: e3b9d1a7f428
Revises: d6a2f8c4e517
Create Date: 2026-12-10 23:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e3b9d1a7f428"
down_revision: Union[str, None] = "d6a2f8c4e517"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "USUARIO", sa.Column("ia_consentida_em", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("USUARIO", "ia_consentida_em")
