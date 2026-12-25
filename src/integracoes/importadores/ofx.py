"""Peças de OFX comuns a todos os bancos.

O OFX 1.0x é SGML: tag com ou sem fechamento, conforme o banco. A leitura
por expressão regular aceita os dois jeitos (pega o texto até o próximo
`<`) sem depender de parser de XML, que recusaria o SGML sem fechamento.
"""

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from src.integracoes.importadores.extrato import ExtratoInvalidoError

# O Brasil não tem horário de verão desde 2019: -03:00 fixo é exato e não
# depende de base de fusos no contêiner.
BRASILIA = timezone(timedelta(hours=-3))

BLOCO = re.compile(r"<STMTTRN>(.*?)</STMTTRN>", re.DOTALL | re.IGNORECASE)
TAG = re.compile(r"<([A-Z0-9.]+)>([^<\r\n]*)", re.IGNORECASE)

# Tipos OFX que são entrada de dinheiro. O resto (DEBIT, PAYMENT, FEE,
# POS...) é saída — a não ser que o valor venha negativo, que manda.
TIPOS_CREDITO = {"CREDIT", "DEP", "INT", "DIV", "DIRECTDEP"}


def eh_ofx(texto: str) -> bool:
    return texto.lstrip()[:200].upper().startswith("OFXHEADER") or "<OFX>" in texto[:2000].upper()


def campos(bloco: str) -> dict[str, str]:
    return {tag.upper(): valor.strip() for tag, valor in TAG.findall(bloco)}


def valor(texto: str) -> Decimal:
    """Aceita "1879,7", "1.879,70" e o "1879.70" do padrão OFX."""
    limpo = texto.strip().replace(" ", "")
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return Decimal(limpo)
    except InvalidOperation as exc:
        raise ExtratoInvalidoError(f"Valor ilegível no extrato: {texto!r}") from exc


def data(texto: str) -> datetime:
    """`20261109221024`, às vezes seguido de `[-3:BRT]`; ou só `20261109`."""
    digitos = re.match(r"\d+", texto.strip())
    bruto = digitos.group(0) if digitos else ""
    try:
        if len(bruto) >= 14:
            lida = datetime.strptime(bruto[:14], "%Y%m%d%H%M%S")
        else:
            lida = datetime.strptime(bruto[:8], "%Y%m%d")
    except ValueError as exc:
        raise ExtratoInvalidoError(f"Data ilegível no OFX: {texto!r}") from exc
    return lida.replace(tzinfo=BRASILIA)


def credito(campos_: dict[str, str], quantia: Decimal) -> bool:
    return quantia > 0 and campos_.get("TRNTYPE", "").upper() in TIPOS_CREDITO
