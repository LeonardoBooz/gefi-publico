"""depósito reconhece vários textos no extrato

Revision ID: f2b8d4e6a913
Revises: e4a7c2d9b351
Create Date: 2026-12-13 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "f2b8d4e6a913"
down_revision: Union[str, None] = "e4a7c2d9b351"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("DEPOSITO", sa.Column("textos", JSONB(), nullable=False, server_default="[]"))
    # O texto único de antes vira o primeiro da lista.
    op.execute("""UPDATE "DEPOSITO" SET textos = jsonb_build_array(reconhecer) WHERE reconhecer <> ''""")
    op.drop_column("DEPOSITO", "reconhecer")


def downgrade() -> None:
    op.add_column("DEPOSITO", sa.Column("reconhecer", sa.String(60), nullable=False, server_default=""))
    # Volta só o primeiro: o esquema antigo guardava um texto.
    op.execute("""UPDATE "DEPOSITO" SET reconhecer = left(coalesce(textos->>0, ''), 60)""")
    op.drop_column("DEPOSITO", "textos")
