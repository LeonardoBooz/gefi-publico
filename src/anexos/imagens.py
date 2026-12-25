"""LEGADO: imagens anexadas antes do cofre, em disco e sem cifra.

Nada novo é gravado aqui: arquivo anexado vai cifrado para o banco
(docs/cofre.md). Este módulo só lê o que já existe, para o navegador de
alguém autorizado cifrar e devolver, e apaga a cópia aberta depois.
"""

import logging
import re
from pathlib import Path

from src import config
from src.service.erros import ConflitoError, NaoEncontradoError

logger = logging.getLogger("gefi.anexos")

_NOME = re.compile(r"^[0-9a-f]{32}\.(png|jpg|webp|pdf)$")

def _tipo(bruto: bytes) -> tuple[str, str]:
    if bruto.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if bruto.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if bruto[:4] == b"RIFF" and bruto[8:12] == b"WEBP":
        return "webp", "image/webp"
    if bruto.startswith(b"%PDF-"):
        return "pdf", "application/pdf"
    raise ConflitoError("O arquivo precisa ser PNG, JPEG, WebP ou PDF")


def _pasta() -> Path:
    pasta = Path(config.ANEXOS_DIRETORIO)
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def ler(nome: str) -> tuple[bytes, str]:
    if not _NOME.match(nome or ""):
        raise NaoEncontradoError("Imagem não encontrada")
    try:
        bruto = (Path(config.ANEXOS_DIRETORIO) / nome).read_bytes()
    except OSError as exc:
        raise NaoEncontradoError("Imagem não encontrada") from exc
    return bruto, _tipo(bruto)[1]


def apagar(nome: str | None) -> None:
    """Nunca levanta: arquivo órfão é melhor que remoção pela metade."""
    if not nome or not _NOME.match(nome):
        return
    try:
        (Path(config.ANEXOS_DIRETORIO) / nome).unlink(missing_ok=True)
    except OSError:
        logger.exception("Falha ao apagar o anexo %s", nome)
