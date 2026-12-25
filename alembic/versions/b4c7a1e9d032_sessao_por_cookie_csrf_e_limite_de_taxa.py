"""sessao por cookie, csrf, trava temporaria e limite de taxa

Revision ID: b4c7a1e9d032
Revises: e8848e99e74a
Create Date: 2026-09-21 20:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4c7a1e9d032'
down_revision: Union[str, Sequence[str], None] = 'e8848e99e74a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# A funcao de limpeza e escrita a mao (o autogenerate nao enxerga funcoes).
# Esta versao acrescenta o expurgo de LIMITE_TAXA.
SQL_FUNCAO_LIMPEZA = """
CREATE OR REPLACE FUNCTION limpar_tokens_expirados(
    retencao interval DEFAULT '1 day'
)
RETURNS TABLE (tabela text, removidas bigint)
LANGUAGE plpgsql
AS $funcao$
DECLARE
    n_sessao bigint;
    n_token  bigint;
    n_limite bigint;
    corte    timestamptz := now() - retencao;
BEGIN
    DELETE FROM "SESSAO"
     WHERE expira_em_absoluto < corte
        OR (revogada_em IS NOT NULL AND revogada_em < corte);
    GET DIAGNOSTICS n_sessao = ROW_COUNT;

    DELETE FROM "TOKEN_EMAIL"
     WHERE expira_em < corte
        OR (usado_em IS NOT NULL AND usado_em < corte);
    GET DIAGNOSTICS n_token = ROW_COUNT;

    DELETE FROM "LIMITE_TAXA" WHERE janela_inicio < corte;
    GET DIAGNOSTICS n_limite = ROW_COUNT;

    RETURN QUERY
        VALUES ('SESSAO'::text, n_sessao),
               ('TOKEN_EMAIL'::text, n_token),
               ('LIMITE_TAXA'::text, n_limite);
END;
$funcao$;
"""

SQL_FUNCAO_ANTERIOR = """
CREATE OR REPLACE FUNCTION limpar_tokens_expirados(
    retencao interval DEFAULT '1 day'
)
RETURNS TABLE (tabela text, removidas bigint)
LANGUAGE plpgsql
AS $funcao$
DECLARE
    n_sessao bigint;
    n_token  bigint;
    corte    timestamptz := now() - retencao;
BEGIN
    DELETE FROM "SESSAO"
     WHERE expira_em_absoluto < corte
        OR (revogada_em IS NOT NULL AND revogada_em < corte);
    GET DIAGNOSTICS n_sessao = ROW_COUNT;

    DELETE FROM "TOKEN_EMAIL"
     WHERE expira_em < corte
        OR (usado_em IS NOT NULL AND usado_em < corte);
    GET DIAGNOSTICS n_token = ROW_COUNT;

    RETURN QUERY
        VALUES ('SESSAO'::text, n_sessao), ('TOKEN_EMAIL'::text, n_token);
END;
$funcao$;
"""


def upgrade() -> None:
    """Upgrade schema."""
    # As sessoes existentes nao sobrevivem a esta migracao, e nao deveriam
    # mesmo: elas foram emitidas para viajar em Authorization: Bearer, o
    # transporte que esta versao abandona. Nenhuma delas tem segredo CSRF,
    # que a partir daqui e obrigatorio. Todo mundo faz login de novo.
    op.execute('DELETE FROM "SESSAO"')

    op.add_column(
        'SESSAO',
        sa.Column('csrf_hash', sa.String(length=64), nullable=False),
    )
    op.add_column(
        'SESSAO',
        sa.Column(
            'ultimo_acesso_em',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text('now()'),
        ),
    )
    # Quem define o valor e o model, nao o banco: o default serviu so para
    # a coluna NOT NULL poder nascer.
    op.alter_column('SESSAO', 'ultimo_acesso_em', server_default=None)

    # Trava temporaria por forca bruta. Solta-se sozinha, ao contrario de
    # `bloqueado_em`, que continua existindo como ultimo recurso.
    op.add_column(
        'USUARIO',
        sa.Column('bloqueado_ate', sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        'LIMITE_TAXA',
        sa.Column('chave', sa.String(length=200), nullable=False),
        sa.Column(
            'janela_inicio', sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column('contagem', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('chave'),
    )
    op.create_index(
        'ix_LIMITE_TAXA_janela_inicio', 'LIMITE_TAXA', ['janela_inicio']
    )

    op.execute(SQL_FUNCAO_LIMPEZA)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(SQL_FUNCAO_ANTERIOR)

    op.drop_index('ix_LIMITE_TAXA_janela_inicio', table_name='LIMITE_TAXA')
    op.drop_table('LIMITE_TAXA')

    op.drop_column('USUARIO', 'bloqueado_ate')
    op.drop_column('SESSAO', 'ultimo_acesso_em')
    op.drop_column('SESSAO', 'csrf_hash')
