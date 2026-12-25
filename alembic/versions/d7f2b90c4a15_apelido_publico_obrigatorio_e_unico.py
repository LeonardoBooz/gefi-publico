"""apelido publico obrigatorio e unico

O apelido passa a ser o identificador PÚBLICO das pessoas, no lugar do
e-mail. Antes desta revisão ele era uma coluna opcional sem uso: agora é
obrigatório e único, porque um identificador público que metade das contas
não tem obriga a interface a cair no e-mail para a outra metade — que é
exatamente o que se quer eliminar.

A ordem importa. A coluna existe e está quase toda nula, então:

1. preenche o que falta, a partir da parte local do e-mail;
2. resolve as colisões com sufixo numérico;
3. só então aplica NOT NULL e o índice único.

Inverter isso faz a migração falhar no primeiro banco com dois
`maria@` de provedores diferentes.

Revision ID: d7f2b90c4a15
Revises: c1a8e5f27b60
Create Date: 2026-09-23 00:20:00.000000

"""

import re
import unicodedata
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d7f2b90c4a15"
down_revision: Union[str, Sequence[str], None] = "c1a8e5f27b60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Repetido de src/service/apelidos.py de propósito: migração não importa
# código da aplicação. Se a regra mudar amanhã, esta revisão continua
# descrevendo o que de fato rodou no banco daquela vez.
_INVALIDOS = re.compile(r"[^a-z0-9._]+")
_REPETIDOS = re.compile(r"[._]{2,}")


def _normalizar(bruto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", bruto.strip().lower())
    sem_acento = sem_acento.encode("ascii", "ignore").decode("ascii")
    limpo = _INVALIDOS.sub("", sem_acento.lstrip("@"))
    return _REPETIDOS.sub(".", limpo).strip("._")[:20]


def upgrade() -> None:
    conexao = op.get_bind()

    linhas = conexao.execute(
        sa.text('SELECT id, email, nome, apelido FROM "USUARIO" ORDER BY data_inscricao')
    ).all()

    tomados: set[str] = {
        linha.apelido for linha in linhas if linha.apelido
    }

    for linha in linhas:
        if linha.apelido:
            continue

        base = (
            _normalizar(linha.email.split("@")[0])
            or _normalizar(linha.nome or "")
            or "pessoa"
        )
        base = base.ljust(3, "0")[:20]

        candidato = base
        sufixo = 2
        while candidato in tomados:
            cauda = str(sufixo)
            candidato = f"{base[: 20 - len(cauda)]}{cauda}"
            sufixo += 1

        tomados.add(candidato)
        conexao.execute(
            sa.text('UPDATE "USUARIO" SET apelido = :a WHERE id = :i'),
            {"a": candidato, "i": linha.id},
        )

    op.alter_column(
        "USUARIO",
        "apelido",
        existing_type=sa.String(length=20),
        nullable=False,
    )
    op.create_index(
        op.f("ix_USUARIO_apelido"), "USUARIO", ["apelido"], unique=True
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_USUARIO_apelido"), table_name="USUARIO")
    op.alter_column(
        "USUARIO",
        "apelido",
        existing_type=sa.String(length=20),
        nullable=True,
    )
