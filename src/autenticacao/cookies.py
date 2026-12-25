"""Transporte da sessão pelo cookie (RFC 6265).

Dois cookies, com propósitos opostos de propósito:

- sessão: `HttpOnly`. É a credencial. Invisível ao JavaScript, então um XSS
  não consegue exfiltrá-la (RFC 6265 §4.1.2.6). Atenção: isso não torna o
  XSS inofensivo — com script na página o atacante ainda faz requisições
  autenticadas; apenas não leva a sessão embora.
- CSRF: legível por JavaScript, porque o cliente PRECISA lê-lo para devolvê-lo
  no cabeçalho. Não é segredo contra quem já está na nossa origem; é prova de
  que a requisição partiu dela. Outro site não lê nossos cookies (política de
  mesma origem) nem põe cabeçalho próprio sem passar pelo preflight de CORS.

`Path=/` e ausência de `Domain` deixam o cookie restrito ao host exato
(RFC 6265 §4.1.2.3 e §4.1.2.4). Com `COOKIE_SECURE`, o nome ganha o prefixo
`__Host-`, que faz o próprio navegador recusar o cookie se algum desses
atributos vier errado.
"""

from fastapi import Response

from src.config import (
    COOKIE_CSRF,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    COOKIE_SESSAO,
)


def _gravar(resposta: Response, nome: str, valor: str, http_only: bool) -> None:
    resposta.set_cookie(
        key=nome,
        value=valor,
        httponly=http_only,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/",
        # Sem max_age: cookie de sessão, descartado ao fechar o navegador.
        # Quem manda na validade é a linha em SESSAO — o navegador restaura
        # cookies de sessão ao reabrir, então confiar nele seria ingênuo
        # (RFC 6265 §8 deixa claro que o servidor não controla o cliente).
    )


def abrir_sessao(resposta: Response, token: str, csrf: str) -> None:
    _gravar(resposta, COOKIE_SESSAO, token, http_only=True)
    _gravar(resposta, COOKIE_CSRF, csrf, http_only=False)


def fechar_sessao(resposta: Response) -> None:
    """Pede ao navegador que descarte os cookies.

    Só faz sentido depois de revogar a sessão no banco: apagar o cookie é
    um pedido ao cliente, não uma garantia. Para o navegador casar o cookie
    a apagar com o que tem guardado, `path` precisa ser idêntico ao da
    gravação (RFC 6265 §3.1).
    """
    for nome in (COOKIE_SESSAO, COOKIE_CSRF):
        resposta.delete_cookie(
            key=nome,
            path="/",
            secure=COOKIE_SECURE,
            samesite=COOKIE_SAMESITE,
        )
