"""conta pessoal

CONTA.tipo separa a "Minhas finanças" de cada usuário (`pessoal`) do
dinheiro compartilhado de um grupo (`caixa`). Toda conta existente vira
caixa, e cada usuário que ainda não foi excluído ganha a sua pessoal, com
o mesmo vínculo de dono que ServiceContas.criar dá a quem cria uma conta.

O downgrade só desfaz o esquema: as contas pessoais ficam, como contas
comuns chamadas "Minhas finanças". Apagá-las levaria lançamentos junto. Um
upgrade seguinte as reconhece e reaproveita.

Revision ID: e5b1d8f3a207
Revises: d3a9c6e1f4b2
Create Date: 2026-12-10 00:30:00.000000

"""

from datetime import datetime, timezone
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "e5b1d8f3a207"
down_revision: Union[str, Sequence[str], None] = "d3a9c6e1f4b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "CONTA",
        sa.Column("tipo", sa.String(length=10), nullable=False, server_default="caixa"),
    )
    op.create_index(
        "uq_conta_pessoal_por_usuario",
        "CONTA",
        ["criador"],
        unique=True,
        postgresql_where=sa.text("tipo = 'pessoal'"),
    )

    conexao = op.get_bind()
    usuarios = conexao.execute(
        sa.text('SELECT id FROM "USUARIO" WHERE NOT conta_excluida')
    ).scalars().all()
    agora = datetime.now(timezone.utc)
    for usuario_id in usuarios:
        # Reaproveita a que um downgrade anterior deixou como conta comum
        # (mesmo nome, criada pela pessoa, só ela de membro), em vez de
        # criar uma segunda "Minhas finanças".
        sobra = conexao.execute(
            sa.text(
                'SELECT c.id FROM "CONTA" c WHERE c.criador = :u '
                "AND c.nome = 'Minhas finanças' AND c.tipo = 'caixa' "
                'AND (SELECT count(*) FROM "MEMBROS" m WHERE m.conta = c.id) = 1 '
                "ORDER BY c.data_criacao LIMIT 1"
            ),
            {"u": usuario_id},
        ).scalar()
        if sobra is not None:
            conexao.execute(
                sa.text('UPDATE "CONTA" SET tipo = \'pessoal\' WHERE id = :id'),
                {"id": sobra},
            )
            continue

        conta_id = uuid4()
        conexao.execute(
            sa.text(
                'INSERT INTO "CONTA" (id, nome, data_criacao, criador, tipo, '
                "quem_credita, quem_debita, exige_alvo_para_concluir, "
                "ao_exceder_reservado) VALUES (:id, 'Minhas finanças', :agora, "
                ":criador, 'pessoal', 'todos', 'todos', false, 'usa_livre')"
            ),
            {"id": conta_id, "agora": agora, "criador": usuario_id},
        )
        conexao.execute(
            sa.text(
                'INSERT INTO "MEMBROS" (id, membro, conta, proprietario, decisor, '
                "pode_creditar, pode_debitar) VALUES (:id, :membro, :conta, "
                "true, true, true, true)"
            ),
            {"id": uuid4(), "membro": usuario_id, "conta": conta_id},
        )


def downgrade() -> None:
    op.drop_index("uq_conta_pessoal_por_usuario", table_name="CONTA")
    op.drop_column("CONTA", "tipo")
