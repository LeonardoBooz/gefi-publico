"""Dados iniciais semeados no startup.

Duas coisas distintas: as predefinições do sistema (categorias e regras de
decisão), que rodam sempre, e um usuário padrão de desenvolvimento, que
SEED_HABILITADO=0 desliga.

Idempotente: roda a cada boot, mas só cria o que ainda não existe.
Também pode ser chamado sozinho:  python -m src.bootstrap
"""

import logging
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.orm.engine import SessionLocal
from src.orm.models import Usuario as UsuarioORM
from src.security import hash_senha
from src.service import conta_pessoal
from src.service.categorias import semear_predefinidas as semear_categorias
from src.service.regras import semear_predefinidas

logger = logging.getLogger("gefi.bootstrap")

SEED_HABILITADO = os.getenv("SEED_HABILITADO", "1").strip().lower() not in (
    "0",
    "false",
    "nao",
    "não",
)
# `or` e não o padrão do getenv: o .env.exemplo traz estas chaves em
# branco, e uma chave presente e vazia não cai no padrão — o usuário
# padrão nascia com e-mail "" e sem senha utilizável.
SEED_EMAIL = os.getenv("SEED_USUARIO_EMAIL") or "admin@gefi.dev"
SEED_SENHA = os.getenv("SEED_USUARIO_SENHA") or "GefiDev@12345"
SEED_NOME = os.getenv("SEED_USUARIO_NOME") or "Admin"
SEED_ULTIMO_NOME = os.getenv("SEED_USUARIO_ULTIMO_NOME") or "Gefi"


def semear_usuario(session: Session) -> UsuarioORM:
    """Cria o usuário padrão se ele ainda não existir e devolve-o."""
    usuario = session.scalars(
        select(UsuarioORM).where(UsuarioORM.email == SEED_EMAIL)
    ).first()

    if usuario is not None:
        # Se alguém desativou ou excluiu logicamente o seed, reabilita —
        # senão não há como entrar num ambiente de desenvolvimento zerado.
        if (
            usuario.conta_excluida
            or not usuario.conta_ativa
            or not usuario.email_verificado
        ):
            usuario.conta_excluida = False
            usuario.conta_ativa = True
            usuario.email_verificado = True
            session.commit()
            logger.warning("Usuário padrão %s reativado", SEED_EMAIL)
        else:
            logger.info("Usuário padrão %s já existe", SEED_EMAIL)
        return usuario

    usuario = UsuarioORM(
        nome=SEED_NOME,
        ultimo_nome=SEED_ULTIMO_NOME,
        email=SEED_EMAIL,
        apelido="admin",
        senha=hash_senha(SEED_SENHA),
        # Já nasce confirmado: é semente de desenvolvimento e não há
        # caixa de entrada para clicar no link.
        email_verificado=True,
    )
    session.add(usuario)
    session.flush()
    conta_pessoal.criar(session, usuario.id)
    session.commit()
    session.refresh(usuario)

    logger.warning(
        "Usuário padrão criado: %s / senha %r (id=%s). "
        "Credencial de desenvolvimento — troque antes de expor a API.",
        SEED_EMAIL,
        SEED_SENHA,
        usuario.id,
    )
    return usuario


def semear_referencia(session: Session) -> None:
    """Predefinições do sistema: regras de decisão e categorias.

    Não é dado de desenvolvimento — é parte do produto, e roda sempre,
    independente de SEED_HABILITADO. Já esteve atrás dessa chave, e uma
    produção com o seed desligado subia sem nenhuma categoria.
    """
    novas = semear_predefinidas(session)
    if novas:
        logger.warning("Regras de decisão predefinidas criadas: %s", novas)
    categorias = semear_categorias(session)
    if categorias:
        logger.warning("Categorias predefinidas criadas: %s", categorias)


def _rodar(passo, descricao: str) -> None:
    """Cada passo na sua sessão: a falha de um não leva o outro junto."""
    session = SessionLocal()
    try:
        passo(session)
    except Exception:
        session.rollback()
        # Um seed que falha não deve impedir a API de subir.
        logger.exception("Falha ao semear %s", descricao)
    finally:
        session.close()


def executar() -> None:
    """Ponto de entrada chamado pelo lifespan da aplicação."""
    _rodar(semear_referencia, "as predefinições do sistema")

    if not SEED_HABILITADO:
        logger.info("Usuário padrão desabilitado (SEED_HABILITADO=0)")
        return
    _rodar(semear_usuario, "o usuário padrão")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    executar()
