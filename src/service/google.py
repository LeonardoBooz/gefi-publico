"""Verificação de ID Token do Google (OpenID Connect)."""

import logging
from dataclasses import dataclass

from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from src.config import GOOGLE_CLIENT_ID, GOOGLE_TOLERANCIA_RELOGIO_SEG
from src.service.erros import IndisponivelError, NaoAutenticadoError

logger = logging.getLogger("gefi.google")

PROVEDOR = "google"


@dataclass(frozen=True)
class IdentidadeGoogle:
    sub: str
    email: str
    email_verificado_no_google: bool
    nome: str | None
    sobrenome: str | None


def verificar_id_token(credencial: str) -> IdentidadeGoogle:
    """Valida o token e devolve as claims que nos interessam.

    `verify_oauth2_token` confere assinatura (contra o JWKS do Google),
    `exp` e `iss`. A audiência só é conferida se for passada — por isso o
    client id é obrigatório: sem ele, um token emitido para OUTRO aplicativo
    passaria na validação.
    """
    if not GOOGLE_CLIENT_ID:
        raise IndisponivelError(
            "Login com Google não está configurado neste servidor"
        )

    try:
        claims = google_id_token.verify_oauth2_token(
            credencial,
            google_requests.Request(),
            audience=GOOGLE_CLIENT_ID,
            clock_skew_in_seconds=GOOGLE_TOLERANCIA_RELOGIO_SEG,
        )
    except (GoogleAuthError, ValueError) as exc:
        logger.info("ID token do Google rejeitado: %s", exc)
        raise NaoAutenticadoError("Credencial do Google inválida") from exc

    sub = claims.get("sub")
    email = claims.get("email")
    if not sub or not email:
        raise NaoAutenticadoError("Credencial do Google sem 'sub' ou 'email'")

    # Se o próprio Google não confirmou o endereço, não seguimos adiante.
    if not claims.get("email_verified", False):
        raise NaoAutenticadoError("E-mail não verificado junto ao Google")

    return IdentidadeGoogle(
        sub=sub,
        email=email.lower(),
        email_verificado_no_google=True,
        nome=claims.get("given_name"),
        sobrenome=claims.get("family_name"),
    )
