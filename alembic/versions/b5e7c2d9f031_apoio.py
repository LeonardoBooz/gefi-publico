"""apoio financeiro e reconhecimento

Revision ID: b5e7c2d9f031
Revises: a8d4e6f1c935
Create Date: 2026-12-11 02:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b5e7c2d9f031"
down_revision: Union[str, None] = "a8d4e6f1c935"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "USUARIO", sa.Column("apoio_visivel", sa.Boolean(), nullable=False, server_default="true")
    )
    op.add_column("USUARIO", sa.Column("apoio_selo", sa.String(length=20), nullable=True))
    op.create_table(
        "APOIO",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=True),
        sa.Column("valor", sa.Numeric(15, 2), nullable=False),
        sa.Column("situacao", sa.String(length=20), nullable=False),
        sa.Column("pix_copia_e_cola", sa.String(length=1000), nullable=True),
        sa.Column("pix_qr_base64", sa.Text(), nullable=True),
        sa.Column("checkout_url", sa.String(length=500), nullable=True),
        sa.Column("mp_pagamento_id", sa.String(length=40), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verificado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("aprovado_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["usuario_id"], ["USUARIO.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_APOIO_usuario_id", "APOIO", ["usuario_id"])
    op.create_index("ix_APOIO_situacao", "APOIO", ["situacao"])
    op.create_index("ix_APOIO_mp_pagamento_id", "APOIO", ["mp_pagamento_id"])


def downgrade() -> None:
    op.drop_index("ix_APOIO_mp_pagamento_id", table_name="APOIO")
    op.drop_index("ix_APOIO_situacao", table_name="APOIO")
    op.drop_index("ix_APOIO_usuario_id", table_name="APOIO")
    op.drop_table("APOIO")
    op.drop_column("USUARIO", "apoio_selo")
    op.drop_column("USUARIO", "apoio_visivel")
