"""Relatos de problema enviados de dentro da aplicação.

Vão para um diretório local, um por pasta, com o relato em JSON e a captura
de tela ao lado. Não há emissor de chamado nem tabela no banco de propósito:
o que se quer agora é ler o que quebrou, e `ls var/reportes` resolve isso.
Quando houver destino de verdade, só este módulo muda.

O que NÃO é gravado importa tanto quanto o que é: o relato guarda a URL, o
navegador e quem reportou, e nada mais do ambiente. Cookie de sessão,
cabeçalho de autorização e token de CSRF ficariam guardados em texto puro
num arquivo que existe justamente para ser aberto e compartilhado.
"""

import base64
import binascii
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from src.config import REPORTE_TELA_MAX_BYTES, REPORTES_DIRETORIO
from src.service.erros import ConflitoError

logger = logging.getLogger("gefi.reportes")

# Assinatura do PNG (RFC 2083 §3.1). Confere-se o conteúdo, e não o que o
# cliente diz que enviou: gravar um arquivo com extensão .png a partir de
# bytes arbitrários é como um upload vira problema.
_ASSINATURA_PNG = b"\x89PNG\r\n\x1a\n"

_PREFIXO_DATA_URL = re.compile(r"^data:image/png;base64,", re.IGNORECASE)


def _decodificar_tela(tela: str) -> bytes:
    """Valida a captura e devolve os bytes do PNG."""
    conteudo = _PREFIXO_DATA_URL.sub("", tela.strip())

    # O base64 cresce ~4/3 sobre o original; barrar antes de decodificar
    # evita materializar na memória algo que já se sabe grande demais.
    if len(conteudo) > REPORTE_TELA_MAX_BYTES * 4 // 3 + 16:
        raise ConflitoError("A captura de tela é grande demais")

    try:
        bruto = base64.b64decode(conteudo, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ConflitoError("A captura de tela não pôde ser lida") from exc

    if len(bruto) > REPORTE_TELA_MAX_BYTES:
        raise ConflitoError("A captura de tela é grande demais")
    if not bruto.startswith(_ASSINATURA_PNG):
        raise ConflitoError("A captura de tela precisa ser um PNG")

    return bruto


def registrar(
    *,
    titulo: str,
    descricao: str,
    esperado: str,
    url: str,
    navegador: str,
    tela: str | None,
    usuario_id: UUID,
    usuario_email: str,
) -> str:
    """Grava o relato e devolve o protocolo (o nome da pasta)."""
    quando = datetime.now(timezone.utc)
    # Ordenável por nome, que é como se lê um diretório destes. O sufixo
    # curto evita colisão entre dois relatos no mesmo segundo.
    protocolo = f"{quando:%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"

    imagem = _decodificar_tela(tela) if tela else None

    pasta = Path(REPORTES_DIRETORIO) / protocolo
    pasta.mkdir(parents=True, exist_ok=True)

    relato = {
        "protocolo": protocolo,
        "quando": quando.isoformat(),
        "titulo": titulo,
        "descricao": descricao,
        "esperado": esperado,
        "url": url,
        "navegador": navegador,
        "usuario_id": str(usuario_id),
        "usuario_email": usuario_email,
        "tela": "tela.png" if imagem else None,
    }
    (pasta / "relato.json").write_text(
        json.dumps(relato, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if imagem:
        (pasta / "tela.png").write_bytes(imagem)

    logger.warning(
        "Reporte %s de %s em %s: %s", protocolo, usuario_email, url, titulo
    )
    return protocolo
