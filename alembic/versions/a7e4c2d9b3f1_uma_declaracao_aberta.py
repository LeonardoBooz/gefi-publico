"""uma declaração aberta por mês de contribuição

Revision ID: a7e4c2d9b3f1
Revises: f4d9a2c6b851
Create Date: 2026-12-11 12:00:00.000000

Antes, a API aceitava várias declarações abertas no mesmo mês (duplo
clique, duas abas, a tesouraria registrando o recebido com a declaração da
pessoa ainda na fila). Confirmar todas lançava o dinheiro em dobro.

Antes do índice, encerra as abertas que sobram, como CONTESTADAS com o
motivo escrito, para a pessoa ver o que houve:
- a mais antiga de cada mês fica aberta; as outras saem como duplicadas;
- num mês já quitado, a que restar sai também.
Entradas em dobro já confirmadas não são desfeitas aqui: dinheiro lançado é
decisão da tesouraria.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "a7e4c2d9b3f1"
down_revision: Union[str, None] = "f4d9a2c6b851"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE "PAGAMENTO_CONTRIBUICAO" p
           SET situacao = 'contestado',
               motivo = 'Declaração duplicada: já havia outra deste mês na fila',
               origem_id = NULL,
               conferido_em = now()
          FROM (
                SELECT id, row_number() OVER (
                         PARTITION BY contribuicao_id ORDER BY declarado_em, id) AS ordem
                  FROM "PAGAMENTO_CONTRIBUICAO"
                 WHERE situacao = 'declarado'
               ) d
         WHERE p.id = d.id AND d.ordem > 1
        """
    )
    op.execute(
        """
        UPDATE "PAGAMENTO_CONTRIBUICAO" p
           SET situacao = 'contestado',
               motivo = 'O mês já estava quitado quando esta declaração chegou',
               origem_id = NULL,
               conferido_em = now()
          FROM "CONTRIBUICAO" c
         WHERE p.contribuicao_id = c.id
           AND p.situacao = 'declarado'
           AND (SELECT coalesce(sum(valor_recebido), 0)
                  FROM "PAGAMENTO_CONTRIBUICAO" q
                 WHERE q.contribuicao_id = c.id AND q.situacao = 'confirmado') >= c.valor_devido
        """
    )
    op.create_index(
        "PAGAMENTO_CONTRIBUICAO_um_aberto_uq",
        "PAGAMENTO_CONTRIBUICAO",
        ["contribuicao_id"],
        unique=True,
        postgresql_where="situacao = 'declarado'",
    )


def downgrade() -> None:
    op.drop_index("PAGAMENTO_CONTRIBUICAO_um_aberto_uq", table_name="PAGAMENTO_CONTRIBUICAO")
