"""exemplos interativos: pessoas temporárias

Marca a pessoa criada por um exemplo da página inicial. Quando o prazo
passa, ela e os caixas do exemplo são apagados (ver src/exemplos).

Revision ID: d6a2f8c4e517
Revises: c2e8a4f6b913
Create Date: 2026-12-10 22:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d6a2f8c4e517"
down_revision: Union[str, None] = "c2e8a4f6b913"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "USUARIO", sa.Column("exemplo_expira_em", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index("ix_USUARIO_exemplo_expira_em", "USUARIO", ["exemplo_expira_em"])


def downgrade() -> None:
    op.drop_index("ix_USUARIO_exemplo_expira_em", table_name="USUARIO")
    op.drop_column("USUARIO", "exemplo_expira_em")
