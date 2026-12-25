"""Foto de perfil.

A imagem vai para disco e o banco guarda só o nome do arquivo. Blob em
coluna sairia caro aqui: o usuário é carregado a cada requisição
autenticada, e ninguém quer arrastar 200 KB de JPEG nessa consulta.

O redimensionamento acontece no navegador, antes do envio (ver
`frontend/src/perfil/imagem.ts`). Não é confiança no cliente — é divisão de
trabalho: o servidor não tem decodificador de imagem instalado, então o que
ele faz é o que dá para fazer sem um, e é o que importa para segurança:
conferir que os bytes são mesmo de uma imagem conhecida e que cabem no
teto. Uma imagem grande demais é recusada, não redimensionada.
"""

import base64
import binascii
import logging
import re
from pathlib import Path
from uuid import UUID, uuid4

from src.config import FOTO_MAX_BYTES, FOTOS_DIRETORIO
from src.service.erros import ConflitoError, NaoEncontradoError

logger = logging.getLogger("gefi.fotos")

# Assinatura e extensão de cada formato aceito. Só dois: PNG para desenho e
# JPEG para foto cobrem tudo, e cada formato a mais é mais superfície.
FORMATOS = {
    b"\x89PNG\r\n\x1a\n": ("png", "image/png"),
    b"\xff\xd8\xff": ("jpg", "image/jpeg"),
}

_PREFIXO_DATA_URL = re.compile(r"^data:image/[a-z+]+;base64,", re.IGNORECASE)

# O nome vem do banco, mas é usado para montar caminho: confere-se o formato
# antes de tocar no disco, para que uma linha adulterada não vire travessia
# de diretório.
_NOME_VALIDO = re.compile(r"^[0-9a-f]{32}\.(png|jpg)$")


def _tipo(bruto: bytes) -> tuple[str, str]:
    for assinatura, formato in FORMATOS.items():
        if bruto.startswith(assinatura):
            return formato
    raise ConflitoError("A imagem precisa ser PNG ou JPEG")


def _diretorio() -> Path:
    destino = Path(FOTOS_DIRETORIO)
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def guardar(imagem: str, anterior: str | None = None) -> str:
    """Valida, grava e devolve o nome do arquivo novo.

    A anterior é apagada só depois de a nova estar no disco: falhar no meio
    deixa a pessoa com a foto velha, que é melhor do que sem nenhuma.
    """
    conteudo = _PREFIXO_DATA_URL.sub("", imagem.strip())

    if len(conteudo) > FOTO_MAX_BYTES * 4 // 3 + 16:
        raise ConflitoError("A imagem é grande demais")

    try:
        bruto = base64.b64decode(conteudo, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ConflitoError("A imagem não pôde ser lida") from exc

    if len(bruto) > FOTO_MAX_BYTES:
        raise ConflitoError("A imagem é grande demais")

    extensao, _ = _tipo(bruto)
    nome = f"{uuid4().hex}.{extensao}"
    (_diretorio() / nome).write_bytes(bruto)

    if anterior:
        apagar(anterior)
    return nome


def apagar(nome: str | None) -> None:
    """Remove o arquivo, se ele existir. Nunca levanta."""
    if not nome or not _NOME_VALIDO.match(nome):
        return
    try:
        (Path(FOTOS_DIRETORIO) / nome).unlink(missing_ok=True)
    except OSError:
        logger.exception("Falha ao apagar a foto %s", nome)


def ler(nome: str) -> tuple[bytes, str]:
    """Bytes da foto e o seu media type, para a resposta HTTP."""
    if not _NOME_VALIDO.match(nome):
        raise NaoEncontradoError("Foto não encontrada")

    caminho = Path(FOTOS_DIRETORIO) / nome
    try:
        bruto = caminho.read_bytes()
    except OSError as exc:
        raise NaoEncontradoError("Foto não encontrada") from exc

    return bruto, _tipo(bruto)[1]


def url_de(usuario_id: UUID, nome: str | None) -> str | None:
    """Endereço público da foto, ou nulo quando não há nenhuma.

    Aponta para o endpoint e não para o arquivo: o acesso é conferido a
    cada leitura, e trocar a foto não deixa a antiga acessível por um
    caminho que alguém guardou.
    """
    return f"/usuarios/{usuario_id}/foto" if nome else None
