"""origem da sessao para gestao de dispositivos

Revision ID: c1a8e5f27b60
Revises: b4c7a1e9d032
Create Date: 2026-09-21 21:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1a8e5f27b60'
down_revision: Union[str, Sequence[str], None] = 'b4c7a1e9d032'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nulos: as sessoes que ja existem foram abertas antes de a origem ser
    # registrada, e nao ha de onde tirar o valor. A tela mostra "origem
    # desconhecida" para elas ate expirarem.
    op.add_column(
        'SESSAO',
        sa.Column('user_agent', sa.String(length=255), nullable=True),
    )
    # 45 caracteres: o maior IPv6 em texto, incluindo a forma com IPv4
    # embutido (ffff:ffff:...:255.255.255.255).
    op.add_column(
        'SESSAO',
        sa.Column('ip', sa.String(length=45), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('SESSAO', 'ip')
    op.drop_column('SESSAO', 'user_agent')
