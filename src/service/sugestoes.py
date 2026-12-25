"""Sugestões enviadas de dentro da aplicação, com texto e/ou áudio.

Mesmo arranjo dos relatos de problema (src/service/reportes.py): uma pasta
por sugestão em disco, com o JSON e o áudio ao lado. A diferença é que esta
também vai por e-mail para CONTATO_EMAIL, com o áudio anexado — é ali que
quem mantém o Gefi lê, sem precisar entrar no servidor.

O disco vem primeiro e o e-mail depois, e falha de e-mail não derruba o
envio: a sugestão já está guardada, e dizer "não deu" a quem gravou dois
minutos de áudio por causa do SMTP seria perder a sugestão à toa.
"""

import base64
import binascii
import json
import logging
import re
import smtplib
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from src import config
from src.notificacao.email import enviar_sugestao
from src.service.erros import ConflitoError

logger = logging.getLogger("gefi.sugestoes")

_PREFIXO_DATA_URL = re.compile(r"^data:[\w/.+-]+(;[\w=-]+)*;base64,", re.IGNORECASE)


def tipo_do_audio(bruto: bytes) -> tuple[str, str] | None:
    """(extensão, MIME) pelos bytes iniciais, ou None se não for áudio aceito.

    Pelo conteúdo, e não pelo que o navegador declara: gravar arquivo com a
    extensão que o cliente escolheu é como um upload vira problema.
    Chrome e Firefox gravam WebM ou Ogg (Opus); o Safari grava MP4 (AAC).
    """
    if bruto.startswith(b"\x1a\x45\xdf\xa3"):  # EBML: WebM/Matroska
        return "webm", "audio/webm"
    if bruto.startswith(b"OggS"):
        return "ogg", "audio/ogg"
    if bruto[4:8] == b"ftyp":  # ISO BMFF: MP4/M4A
        return "m4a", "audio/mp4"
    return None


def _decodificar_audio(audio: str) -> tuple[bytes, str, str]:
    conteudo = _PREFIXO_DATA_URL.sub("", audio.strip())
    limite = config.SUGESTAO_AUDIO_MAX_BYTES

    if len(conteudo) > limite * 4 // 3 + 16:
        raise ConflitoError("O áudio é longo demais")
    try:
        bruto = base64.b64decode(conteudo, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ConflitoError("O áudio não pôde ser lido") from exc
    if len(bruto) > limite:
        raise ConflitoError("O áudio é longo demais")

    tipo = tipo_do_audio(bruto)
    if tipo is None:
        raise ConflitoError("Formato de áudio não reconhecido")
    return bruto, *tipo


def registrar(
    *,
    texto: str,
    audio: str | None,
    duracao_segundos: int | None,
    url: str,
    usuario_id: UUID,
    usuario_nome: str,
    usuario_email: str,
) -> str:
    """Grava a sugestão, encaminha por e-mail e devolve o protocolo."""
    quando = datetime.now(timezone.utc)
    protocolo = f"{quando:%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"

    # Valida antes de criar a pasta: áudio inválido não deixa pasta órfã.
    som = _decodificar_audio(audio) if audio else None

    pasta = Path(config.SUGESTOES_DIRETORIO) / protocolo
    pasta.mkdir(parents=True, exist_ok=True)

    nome_audio = f"audio.{som[1]}" if som else None
    registro = {
        "protocolo": protocolo,
        "quando": quando.isoformat(),
        "texto": texto.strip(),
        "audio": nome_audio,
        "duracao_segundos": duracao_segundos,
        "url": url,
        "usuario_id": str(usuario_id),
        "usuario_email": usuario_email,
    }
    (pasta / "sugestao.json").write_text(
        json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if som:
        (pasta / nome_audio).write_bytes(som[0])

    logger.warning("Sugestão %s de %s", protocolo, usuario_email)

    if config.CONTATO_EMAIL:
        try:
            enviar_sugestao(
                config.CONTATO_EMAIL,
                protocolo=protocolo,
                nome=usuario_nome,
                email=usuario_email,
                texto=texto.strip(),
                url=url,
                audio=(som[0], nome_audio, som[2]) if som else None,
            )
        except (smtplib.SMTPException, OSError):
            logger.exception("Sugestão %s gravada, mas o e-mail falhou", protocolo)

    return protocolo
