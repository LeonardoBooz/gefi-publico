"""A conta pessoal ("Minhas finanças"): uma por usuário, só o dono vê.

Mesma tabela das contas compartilhadas (CONTA, com `tipo = pessoal`), para
lançamentos, categorias, projetos e importação funcionarem sem código
duplicado. O que a distingue fica nas travas: não aceita membro, convite
nem decisão, e não pode ser removida (ver docs/redesenho-caixas.md).

Nasce junto com o usuário — no cadastro, no primeiro login pelo Google e no
seed. `garantir` cobre quem ficou sem (usuário anterior à migração que
falhou, por exemplo) sem que a tela precise saber disso.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.orm.models import PAPEL_ADMINISTRADOR, TIPO_CONTA_PESSOAL
from src.orm.models import Conta as ContaORM
from src.orm.models import Membros as MembroORM
from src.service.erros import ConflitoError

NOME_CONTA_PESSOAL = "Minhas finanças"


def da_pessoa(session: Session, usuario_id: UUID) -> ContaORM | None:
    return session.scalars(
        select(ContaORM).where(
            ContaORM.criador == usuario_id, ContaORM.tipo == TIPO_CONTA_PESSOAL
        )
    ).first()


def criar(session: Session, usuario_id: UUID) -> ContaORM:
    """Acrescenta a conta pessoal à sessão, sem commit.

    Sem commit de propósito: quem cria o usuário grava os dois juntos, e um
    usuário sem conta pessoal nunca chega a existir.
    """
    conta = ContaORM(
        nome=NOME_CONTA_PESSOAL, criador=usuario_id, tipo=TIPO_CONTA_PESSOAL
    )
    session.add(conta)
    session.flush()
    # O dono acumula tudo. Na pessoal não há com quem dividir.
    session.add(
        MembroORM(
            membro=usuario_id,
            conta=conta.id,
            papel=PAPEL_ADMINISTRADOR,
        )
    )
    return conta


def garantir(session: Session, usuario_id: UUID) -> ContaORM:
    """A conta pessoal da pessoa, criando se faltar."""
    conta = da_pessoa(session, usuario_id)
    if conta is None:
        conta = criar(session, usuario_id)
        session.commit()
        session.refresh(conta)
    return conta


def recusar_se_pessoal(conta: ContaORM | None, acao: str) -> None:
    """Barra o que só faz sentido em conta compartilhada."""
    if conta is not None and conta.tipo == TIPO_CONTA_PESSOAL:
        raise ConflitoError(f"A conta pessoal não aceita {acao}")
