"""Limite de requisições por janela fixa, contado no Postgres.

Por que no banco e não em memória: com mais de um worker uvicorn, um
contador em processo vira um contador por worker — o limite real fica
multiplicado pelo número de processos e some a cada reinício. O UPSERT
abaixo é atômico, então todos os workers somam na mesma linha.

O identificador nunca entra em claro na chave. Para IP isso é privacidade
(a tabela deixa de ser um registro de quem acessou de onde); para e-mail é
também o que impede a tabela de virar uma lista de endereços tentados.

Resposta ao estourar: 429 com Retry-After (RFC 6585 §4 e RFC 9110 §10.2.3).
"""

import hashlib

from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from src.config import LIMITES_HABILITADOS
from src.orm.models import LimiteTaxa
from src.service.erros import LimiteExcedidoError

MENSAGEM = "Tentativas demais. Aguarde antes de tentar de novo."

# Janela fixa: a primeira requisição abre a janela, as seguintes somam. Se a
# janela atual já venceu, a mesma instrução a reinicia — daí os dois CASE
# olharem para `janela_inicio`. O RETURNING evita uma segunda ida ao banco.
SQL_CONSUMIR = text(
    """
    INSERT INTO "LIMITE_TAXA" (chave, janela_inicio, contagem)
         VALUES (:chave, now(), 1)
    ON CONFLICT (chave) DO UPDATE
            SET contagem = CASE
                    WHEN "LIMITE_TAXA".janela_inicio
                         <= now() - make_interval(secs => :janela)
                    THEN 1
                    ELSE "LIMITE_TAXA".contagem + 1
                END,
                janela_inicio = CASE
                    WHEN "LIMITE_TAXA".janela_inicio
                         <= now() - make_interval(secs => :janela)
                    THEN now()
                    ELSE "LIMITE_TAXA".janela_inicio
                END
      RETURNING contagem,
                EXTRACT(EPOCH FROM (
                    janela_inicio + make_interval(secs => :janela) - now()
                ))::int AS faltam
    """
)


def _chave(escopo: str, identificador: str) -> str:
    digest = hashlib.sha256(identificador.encode("utf-8")).hexdigest()[:32]
    return f"{escopo}:{digest}"


def consumir(
    session: Session,
    escopo: str,
    identificador: str,
    limite: tuple[int, int],
) -> None:
    """Soma uma tentativa e levanta LimiteExcedidoError se passar do teto.

    Faz commit próprio de propósito: a tentativa precisa ficar contada mesmo
    quando a requisição termina em erro — que é justamente o caso do login
    que falha, o mais importante de contar.
    """
    if not LIMITES_HABILITADOS:
        return

    tentativas, janela = limite
    linha = session.execute(
        SQL_CONSUMIR, {"chave": _chave(escopo, identificador), "janela": janela}
    ).one()
    session.commit()

    if linha.contagem > tentativas:
        raise LimiteExcedidoError(MENSAGEM, linha.faltam)


def liberar(session: Session, escopo: str, identificador: str) -> None:
    """Zera o contador depois de uma tentativa bem-sucedida.

    Sem isto, o login que dá certo gastaria a mesma cota do que erra, e
    quem entra várias vezes no mesmo intervalo — trocando de dispositivo,
    reabrindo o navegador — tomaria 429 sem ter feito nada de errado.
    Quem acertou a senha não é o atacante que o limite existe para segurar.
    """
    if not LIMITES_HABILITADOS:
        return

    session.execute(
        delete(LimiteTaxa).where(
            LimiteTaxa.chave == _chave(escopo, identificador)
        )
    )
    session.commit()
