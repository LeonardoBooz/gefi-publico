"""Rotina de limpeza de tokens, definida como função no próprio banco.

A regra de descarte vive no Postgres (`limpar_tokens_expirados`), não no
Python: assim ela pode ser chamada pela aplicação, por um cron externo, por
pg_cron ou na mão via psql, sempre com o mesmo critério.

O corte nunca é por idade da linha, e sim por "está morta há mais de X":
uma sessão só é apagada depois que o teto absoluto já passou (ou que ela foi
revogada) há mais do que o período de retenção. Assim, aumentar
SESSAO_VIDA_MAXIMA_HORAS nunca faz a limpeza comer sessão viva.
"""

import logging

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

logger = logging.getLogger("gefi.manutencao")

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

    -- Contadores de limite: a janela mais longa é de uma hora, então
    -- qualquer linha além da retenção já cumpriu o seu papel. Sem isto a
    -- tabela cresceria sem teto, porque a chave inclui e-mails tentados
    -- que nem existem no cadastro.
    DELETE FROM "LIMITE_TAXA" WHERE janela_inicio < corte;
    GET DIAGNOSTICS n_limite = ROW_COUNT;

    RETURN QUERY
        VALUES ('SESSAO'::text, n_sessao),
               ('TOKEN_EMAIL'::text, n_token),
               ('LIMITE_TAXA'::text, n_limite);
END;
$funcao$;
"""


def instalar_rotinas(engine: Engine) -> None:
    """Cria/atualiza a função no banco. Idempotente."""
    with engine.begin() as conexao:
        conexao.execute(text(SQL_FUNCAO_LIMPEZA))


def limpar_tokens_expirados(session: Session, retencao_dias: int = 1) -> dict[str, int]:
    """Executa a função e devolve quantas linhas saíram de cada tabela."""
    resultado = session.execute(
        text(
            "SELECT tabela, removidas "
            "FROM limpar_tokens_expirados(make_interval(days => :dias))"
        ),
        {"dias": retencao_dias},
    )
    removidas = {tabela: quantidade for tabela, quantidade in resultado}
    session.commit()
    return removidas


if __name__ == "__main__":
    from src.config import TOKENS_RETENCAO_DIAS
    from src.orm.engine import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    sessao = SessionLocal()
    try:
        total = limpar_tokens_expirados(sessao, TOKENS_RETENCAO_DIAS)
        logger.info("Limpeza concluída: %s", total)
    finally:
        sessao.close()
