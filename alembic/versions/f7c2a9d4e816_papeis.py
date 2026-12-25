"""papeis: administrador, tesoureiro e membro

Troca as quatro marcas de cada vínculo (proprietário, decisor, pode
creditar, pode debitar) e as duas políticas da conta (quem credita, quem
debita) por um PAPEL no vínculo e uma política só, QUEM_LANCA, na conta.
Ver docs/redesenho-caixas.md.

Conversão:
- proprietário → administrador;
- conta com "todos" nas duas pontas → quem_lanca = todos, e o resto das
  pessoas fica como membro (continuam lançando, pela política);
- conta com "promovidos" em alguma ponta → quem_lanca = tesouraria, e quem
  tinha marca de lançar vira tesoureiro;
- convite pendente: mesma regra, pelo que ele propunha;
- regra de decisão: "decisores" vira "todos" (o papel de decisor deixa de
  existir) e "proprietarios" vira "administradores".

As colunas antigas ficam no banco, com valor padrão, até a fase 5: assim um
downgrade não depende de reconstruir o que se perdeu. O ORM já não as usa.

Revision ID: f7c2a9d4e816
Revises: e5b1d8f3a207
Create Date: 2026-12-10 02:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f7c2a9d4e816"
down_revision: Union[str, Sequence[str], None] = "e5b1d8f3a207"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RENOMEADAS = {
    "Maioria simples dos decisores": "Maioria simples entre todos",
    "Unanimidade dos decisores": "Unanimidade entre todos",
    "Proprietario decide": "Administradores decidem",
}


def upgrade() -> None:
    op.add_column(
        "MEMBROS",
        sa.Column("papel", sa.String(15), nullable=False, server_default="membro"),
    )
    op.add_column(
        "CONVITE",
        sa.Column("papel", sa.String(15), nullable=False, server_default="membro"),
    )
    op.add_column(
        "CONTA",
        sa.Column("quem_lanca", sa.String(12), nullable=False, server_default="tesouraria"),
    )

    op.execute(
        """UPDATE "CONTA" SET quem_lanca = CASE
             WHEN quem_credita = 'todos' AND quem_debita = 'todos' THEN 'todos'
             ELSE 'tesouraria' END"""
    )
    op.execute(
        """UPDATE "MEMBROS" m SET papel = CASE
             WHEN m.proprietario THEN 'administrador'
             WHEN c.quem_lanca = 'tesouraria' AND (m.pode_creditar OR m.pode_debitar)
               THEN 'tesoureiro'
             ELSE 'membro' END
           FROM "CONTA" c WHERE c.id = m.conta"""
    )
    op.execute(
        """UPDATE "CONVITE" v SET papel = CASE
             WHEN c.quem_lanca = 'tesouraria' AND (v.pode_creditar OR v.pode_debitar)
               THEN 'tesoureiro'
             ELSE 'membro' END
           FROM "CONTA" c WHERE c.id = v.conta_id"""
    )

    op.execute("""UPDATE "REGRA_DECISAO" SET quem_vota = 'todos' WHERE quem_vota = 'decisores'""")
    op.execute(
        """UPDATE "REGRA_DECISAO" SET quem_vota = 'administradores'
           WHERE quem_vota = 'proprietarios'"""
    )
    conexao = op.get_bind()
    for antiga, nova in RENOMEADAS.items():
        conexao.execute(
            sa.text(
                'UPDATE "REGRA_DECISAO" SET descricao = :nova '
                "WHERE descricao = :antiga AND conta_id IS NULL"
            ),
            {"antiga": antiga, "nova": nova},
        )

    # Colunas antigas: continuam lá, mas quem grava já não as preenche.
    for coluna in ("proprietario", "decisor", "pode_creditar", "pode_debitar"):
        op.alter_column("MEMBROS", coluna, server_default=sa.false())
    for coluna in ("decisor", "pode_creditar", "pode_debitar"):
        op.alter_column("CONVITE", coluna, server_default=sa.false())
    for coluna in ("quem_credita", "quem_debita"):
        op.alter_column("CONTA", coluna, server_default="todos")


def downgrade() -> None:
    # Reconstrói as marcas a partir do papel, para quem foi criado depois do
    # upgrade e nunca as teve preenchidas.
    op.execute(
        """UPDATE "MEMBROS" SET
             proprietario = (papel = 'administrador'),
             decisor = true,
             pode_creditar = (papel IN ('administrador', 'tesoureiro')),
             pode_debitar = (papel IN ('administrador', 'tesoureiro'))"""
    )
    op.execute(
        """UPDATE "CONVITE" SET decisor = true,
             pode_creditar = (papel = 'tesoureiro'),
             pode_debitar = (papel = 'tesoureiro')"""
    )
    op.execute(
        """UPDATE "CONTA" SET
             quem_credita = CASE WHEN quem_lanca = 'todos' THEN 'todos' ELSE 'promovidos' END,
             quem_debita = CASE WHEN quem_lanca = 'todos' THEN 'todos' ELSE 'promovidos' END"""
    )
    op.execute(
        """UPDATE "REGRA_DECISAO" SET quem_vota = 'proprietarios'
           WHERE quem_vota = 'administradores'"""
    )
    conexao = op.get_bind()
    for antiga, nova in RENOMEADAS.items():
        conexao.execute(
            sa.text(
                'UPDATE "REGRA_DECISAO" SET descricao = :antiga '
                "WHERE descricao = :nova AND conta_id IS NULL"
            ),
            {"antiga": antiga, "nova": nova},
        )
    op.drop_column("CONTA", "quem_lanca")
    op.drop_column("CONVITE", "papel")
    op.drop_column("MEMBROS", "papel")
