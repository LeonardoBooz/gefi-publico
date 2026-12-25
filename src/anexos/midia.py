"""O que se aceita como link, vídeo e conteúdo incorporado.

Nada do que a pessoa cola vira HTML na página. De um `<iframe>` colado,
aproveita-se só o `src`, e só quando aponta para um serviço conhecido: um
iframe arbitrário dentro do Gefi seria uma página de terceiros falando com
cara de Gefi (um "digite sua senha" falso, por exemplo).

O servidor nunca acessa as URLs: sem pré-visualização buscada aqui, não
há como usar o Gefi para sondar a rede interna (SSRF).
"""

import html
import re
from urllib.parse import parse_qs, urlsplit

from src.service.erros import ConflitoError

MAX_URL = 2000

# host -> prefixo de caminho exigido ("" = qualquer caminho).
INCORPORAVEIS: dict[str, str] = {
    "www.youtube-nocookie.com": "/embed/",
    "player.vimeo.com": "/video/",
    "www.loom.com": "/embed/",
    "www.google.com": "/maps/embed",
    "docs.google.com": "",
    "drive.google.com": "",
    "calendar.google.com": "/calendar/embed",
    "lookerstudio.google.com": "/embed/",
    "www.figma.com": "/embed",
    "embed.figma.com": "",
    "www.canva.com": "/design/",
    "open.spotify.com": "/embed/",
    "codepen.io": "",
    "miro.com": "/app/live-embed/",
    "airtable.com": "/embed/",
    "form.typeform.com": "",
    "app.powerbi.com": "",
}

_SRC = re.compile(r"""\bsrc\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_LOOM_ID = re.compile(r"^[0-9a-f]{32}$")


def _partes(texto: str, so_https: bool):
    texto = texto.strip()
    if not texto or len(texto) > MAX_URL:
        raise ConflitoError("Endereço vazio ou longo demais")
    partes = urlsplit(texto)
    esquemas = ("https",) if so_https else ("http", "https")
    if partes.scheme.lower() not in esquemas or not partes.hostname:
        raise ConflitoError(
            "Use um endereço completo começando com https://"
            if so_https
            else "Use um endereço completo começando com http:// ou https://"
        )
    if partes.username or partes.password:
        raise ConflitoError("Endereço com usuário e senha não é aceito")
    return partes


def link(texto: str) -> str:
    _partes(texto, so_https=False)
    return texto.strip()


def dominio(url: str) -> str:
    host = urlsplit(url).hostname or ""
    return host.removeprefix("www.")


def video(texto: str) -> str | None:
    """Endereço do player oficial, ou None se não for de vídeo conhecido."""
    partes = _partes(texto, so_https=False)
    host = partes.hostname.lower().removeprefix("www.").removeprefix("m.")
    caminho = [p for p in partes.path.split("/") if p]

    if host in ("youtube.com", "youtube-nocookie.com", "youtu.be"):
        if host == "youtu.be":
            ident = caminho[0] if caminho else ""
        elif caminho[:1] == ["watch"]:
            ident = parse_qs(partes.query).get("v", [""])[0]
        elif len(caminho) >= 2 and caminho[0] in ("shorts", "embed", "live", "v"):
            ident = caminho[1]
        else:
            ident = ""
        if not _YOUTUBE_ID.match(ident):
            raise ConflitoError("Não reconheci o vídeo do YouTube nesse endereço")
        # O domínio "nocookie" não grava cookie de rastreio até o play.
        return f"https://www.youtube-nocookie.com/embed/{ident}"

    if host in ("vimeo.com", "player.vimeo.com"):
        numeros = [p for p in caminho if p.isdigit()]
        if not numeros:
            raise ConflitoError("Não reconheci o vídeo do Vimeo nesse endereço")
        ident = numeros[0]
        # Vídeo não listado: o hash vem depois do id ou no parâmetro h.
        depois = caminho[caminho.index(ident) + 1 :]
        chave = parse_qs(partes.query).get("h", [depois[0] if depois else ""])[0]
        sufixo = f"?h={chave}" if re.fullmatch(r"[0-9a-f]{6,20}", chave or "") else ""
        return f"https://player.vimeo.com/video/{ident}{sufixo}"

    if host == "loom.com":
        if len(caminho) >= 2 and caminho[0] in ("share", "embed") and _LOOM_ID.match(caminho[1]):
            return f"https://www.loom.com/embed/{caminho[1]}"
        raise ConflitoError("Não reconheci o vídeo do Loom nesse endereço")

    return None


def exigir_video(texto: str) -> str:
    endereco = video(texto)
    if endereco is None:
        raise ConflitoError("Vídeo precisa ser do YouTube, Vimeo ou Loom")
    return endereco


def incorporacao(texto: str) -> str:
    """Aceita a URL ou o código <iframe> que o serviço oferece."""
    texto = texto.strip()
    if "<" in texto:
        achado = _SRC.search(texto)
        if not achado:
            raise ConflitoError("Não encontrei o endereço (src) nesse código")
        texto = html.unescape(achado.group(1))

    endereco = video(texto)
    if endereco is not None:
        return endereco

    partes = _partes(texto, so_https=True)
    host = partes.hostname.lower()
    prefixo = INCORPORAVEIS.get(host)
    if prefixo is None or not partes.path.startswith(prefixo):
        raise ConflitoError(
            "Esse serviço não está entre os que dá para incorporar. "
            "Adicione como link."
        )
    return texto
