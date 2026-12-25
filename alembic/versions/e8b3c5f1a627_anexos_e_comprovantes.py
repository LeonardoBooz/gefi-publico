"""anexo em transação e comprovante de pagamento

Revision ID: e8b3c5f1a627
Revises: d6a2e9b4c718
Create Date: 2026-12-10 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e8b3c5f1a627"
down_revision: Union[str, None] = "d6a2e9b4c718"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("ANEXO", sa.Column("transacao_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("ANEXO_transacao_id_fkey", "ANEXO", "TRANSACAO", ["transacao_id"], ["id"])
    op.create_index(op.f("ix_ANEXO_transacao_id"), "ANEXO", ["transacao_id"])
    op.add_column("ANEXO", sa.Column("pagamento_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "ANEXO_pagamento_id_fkey", "ANEXO", "PAGAMENTO_CONTRIBUICAO", ["pagamento_id"], ["id"]
    )
    op.create_index(op.f("ix_ANEXO_pagamento_id"), "ANEXO", ["pagamento_id"])
    op.drop_constraint("ANEXO_um_dono_ck", "ANEXO", type_="check")
    op.create_check_constraint(
        "ANEXO_um_dono_ck",
        "ANEXO",
        "num_nonnulls(decisao_id, projeto_id, transacao_id, pagamento_id) = 1",
    )


def downgrade() -> None:
    # Anexos de transação não cabem no desenho anterior: saem (os arquivos
    # em disco ficam órfãos, o que é inofensivo).
    op.execute('DELETE FROM "ANEXO" WHERE transacao_id IS NOT NULL OR pagamento_id IS NOT NULL')
    op.drop_constraint("ANEXO_um_dono_ck", "ANEXO", type_="check")
    op.create_check_constraint("ANEXO_um_dono_ck", "ANEXO", "(decisao_id IS NULL) <> (projeto_id IS NULL)")
    op.drop_index(op.f("ix_ANEXO_pagamento_id"), table_name="ANEXO")
    op.drop_constraint("ANEXO_pagamento_id_fkey", "ANEXO", type_="foreignkey")
    op.drop_column("ANEXO", "pagamento_id")
    op.drop_index(op.f("ix_ANEXO_transacao_id"), table_name="ANEXO")
    op.drop_constraint("ANEXO_transacao_id_fkey", "ANEXO", type_="foreignkey")
    op.drop_column("ANEXO", "transacao_id")
