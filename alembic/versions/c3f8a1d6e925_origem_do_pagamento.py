"""origem do pagamento de contribuição

Revision ID: c3f8a1d6e925
Revises: b5e7c2d9f031
Create Date: 2026-12-10 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3f8a1d6e925"
down_revision: Union[str, None] = "b5e7c2d9f031"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("PAGAMENTO_CONTRIBUICAO", sa.Column("origem_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "PAGAMENTO_CONTRIBUICAO_origem_id_fkey",
        "PAGAMENTO_CONTRIBUICAO",
        "TRANSACAO",
        ["origem_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "PAGAMENTO_CONTRIBUICAO_origem_id_key", "PAGAMENTO_CONTRIBUICAO", ["origem_id"]
    )


def downgrade() -> None:
    op.drop_constraint("PAGAMENTO_CONTRIBUICAO_origem_id_key", "PAGAMENTO_CONTRIBUICAO", type_="unique")
    op.drop_constraint("PAGAMENTO_CONTRIBUICAO_origem_id_fkey", "PAGAMENTO_CONTRIBUICAO", type_="foreignkey")
    op.drop_column("PAGAMENTO_CONTRIBUICAO", "origem_id")
