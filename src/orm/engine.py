from datetime import datetime

from sqlalchemy import DateTime, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from src.config import DATABASE_URL

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    # Todo datetime vira TIMESTAMPTZ: sem isto, comparar o `agora()` (aware)
    # com um valor lido do banco (naive) levanta TypeError na expiração.
    type_annotation_map = {datetime: DateTime(timezone=True)}


def criar_tabelas() -> None:
    """Cria o schema a partir dos models.

    Suficiente para desenvolvimento; para produção o passo seguinte é trocar
    isto por migrações versionadas (Alembic).
    """
    from src.orm import models  # noqa: F401  (registra os models no metadata)
    from src.orm.manutencao import instalar_rotinas

    Base.metadata.create_all(engine)
    instalar_rotinas(engine)
