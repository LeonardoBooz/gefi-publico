"""reserva: dinheiro posto em projeto, direto ou por decisão

O reservado de um projeto deixa de ser derivado das decisões aprovadas e
passa a ser a soma de RESERVA. Assim a tesouraria reserva e libera direto,
sem assembleia, e a decisão aprovada continua reservando: vira uma linha
aqui. A CONTA ganha `reserva_votacao_acima`, o limite acima do qual a
reserva precisa de votação. Ver docs/redesenho-caixas.md.

Conversão: cada decisão aprovada cuja opção vencedora destina valor a um
projeto vira uma reserva, assinada por quem propôs a decisão, na data da
aprovação. O downgrade só derruba a tabela: as decisões continuam lá e o
cálculo antigo volta a valer (reservas diretas se perdem).

Revision ID: b4f1c7e9d230
Revises: a8d3e6b2c519
Create Date: 2026-12-10 15:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b4f1c7e9d230"
down_revision: Union[str, None] = "a8d3e6b2c519"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("CONTA", sa.Column("reserva_votacao_acima", sa.Numeric(15, 2), nullable=True))
    op.create_table(
        "RESERVA",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("projeto_id", sa.Uuid(), sa.ForeignKey("PROJETO.id"), nullable=False),
        sa.Column("valor", sa.Numeric(15, 5), nullable=False),
        sa.Column("feita_por", sa.Uuid(), sa.ForeignKey("USUARIO.id"), nullable=False),
        sa.Column("feita_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("motivo", sa.String(200), nullable=False),
        sa.Column("decisao_id", sa.Uuid(), sa.ForeignKey("DECISAO.id"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("decisao_id", name="RESERVA_decisao_id_key"),
    )
    op.create_index("ix_RESERVA_projeto_id", "RESERVA", ["projeto_id"])

    op.execute(
        """
        INSERT INTO "RESERVA" (id, projeto_id, valor, feita_por, feita_em, motivo, decisao_id)
        SELECT gen_random_uuid(), o.projeto_id, o.valor, m.membro,
               COALESCE(d.data_efetivacao, d.data_proposicao), '', d.id
          FROM "DECISAO" d
          JOIN "OPCAO_DECISAO" o ON o.id = d.opcao_vencedora_id
          JOIN "MEMBROS" m ON m.id = d.proposta_por
         WHERE d.situacao = 'aprovada'
           AND o.projeto_id IS NOT NULL
           AND o.valor IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_table("RESERVA")
    op.drop_column("CONTA", "reserva_votacao_acima")
