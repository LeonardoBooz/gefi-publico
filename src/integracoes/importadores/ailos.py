"""Leitor de extrato da Ailos (cooperativas do sistema Ailos).

O internet banking exporta três formatos: OFX, CSV e PDF. Lemos os dois
primeiros. O PDF é feito para gente, não para máquina: extrair tabela dele
depende de posição de texto na página e quebra na primeira mudança de
layout, e os outros dois trazem a mesma informação de forma estruturada.

Particularidades da Ailos, conferidas nos arquivos reais:

- O OFX é SGML 1.02 (tags sem fechamento), em CP1252, com vírgula
  decimal ("1879,7") — fora do padrão OFX, que pede ponto.
- Cada dia vem num `<BANKTRANLIST>` próprio, e o primeiro traz uma linha
  "SALDO ANTERIOR" que não é movimentação e não pode virar lançamento.
- O FITID só existe em parte das linhas (PIX, pagamentos); em débito de
  cartão, aplicação e cotas vem vazio. Sem ele a digital cai nos campos.
- No CSV, a coluna `ID` é o mesmo FITID do OFX, e `DataTransacao` é o
  mesmo instante do `DTPOSTED`. A coluna `Data` é a data CONTÁBIL, que
  num PIX de sábado à noite já é segunda: usá-la faria o mesmo lançamento
  ter digitais diferentes no OFX e no CSV.
- Os horários são de Brasília (ver `ofx.BRASILIA`).
"""

import csv
import io
from datetime import datetime

from src.integracoes.importadores import ofx
from src.integracoes.importadores.extrato import (
    ExtratoInvalidoError,
    ExtratoLido,
    LinhaExtrato,
)

BRASILIA = ofx.BRASILIA


def ler(bruto: bytes) -> ExtratoLido:
    texto = _decodificar(bruto)
    inicio = texto.lstrip()[:200].upper()

    if ofx.eh_ofx(texto):
        return ExtratoLido(formato="ofx", linhas=_ler_ofx(texto))
    if inicio.startswith("CONTA;"):
        return ExtratoLido(formato="csv", linhas=_ler_csv(texto))

    raise ExtratoInvalidoError(
        "Este arquivo não parece um extrato da Ailos. Exporte o extrato em "
        "OFX ou CSV pelo internet banking e envie o arquivo sem alterar."
    )


def _decodificar(bruto: bytes) -> str:
    """UTF-8 se for válido, senão CP1252 — que é o que o OFX declara.

    A ordem importa: todo byte é CP1252 válido, então tentar CP1252
    primeiro "funcionaria" sempre e estragaria os acentos de um UTF-8.
    """
    try:
        return bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return bruto.decode("cp1252", errors="replace")


_valor = ofx.valor


def _descricao(texto: str) -> str:
    return " ".join(texto.split())


def _eh_saldo(descricao: str) -> bool:
    return descricao.upper().startswith("SALDO")


def _ler_ofx(texto: str) -> list[LinhaExtrato]:
    linhas = []
    for bloco in ofx.BLOCO.findall(texto):
        campos = ofx.campos(bloco)
        descricao = _descricao(campos.get("NAME") or campos.get("MEMO", ""))
        if _eh_saldo(descricao):
            continue

        if "TRNAMT" not in campos or "DTPOSTED" not in campos:
            raise ExtratoInvalidoError("Lançamento sem valor ou sem data no OFX")
        valor = _valor(campos["TRNAMT"])
        if valor == 0:
            continue

        if valor < 0:
            credito = False
        else:
            credito = campos.get("TRNTYPE", "").upper() in ofx.TIPOS_CREDITO

        fitid = campos.get("FITID", "")
        linhas.append(
            LinhaExtrato(
                data=ofx.data(campos["DTPOSTED"]),
                valor=abs(valor),
                credito=credito,
                descricao=descricao,
                identificador=fitid if fitid and fitid != "0" else None,
            )
        )
    return linhas


def _ler_csv(texto: str) -> list[LinhaExtrato]:
    """O CSV vem em blocos, um por dia, cada um com o próprio cabeçalho.

    Por isso o cabeçalho é relido a cada vez que aparece, em vez de
    assumido na primeira linha: as linhas de topo (conta, titular, saldo)
    e as linhas "Data do Extrato" entre os blocos não são movimentação.
    """
    linhas = []
    cabecalho: dict[str, int] | None = None

    for registro in csv.reader(io.StringIO(texto), delimiter=";"):
        if not registro or not any(c.strip() for c in registro):
            cabecalho = None
            continue
        if registro[0].strip() == "ID" and "Titulo" in registro:
            cabecalho = {nome.strip(): i for i, nome in enumerate(registro)}
            continue
        if cabecalho is None:
            continue

        def campo(nome: str) -> str:
            i = cabecalho.get(nome)
            return registro[i].strip() if i is not None and i < len(registro) else ""

        descricao = _descricao(campo("Titulo"))
        tipo = campo("Tipo").lower()
        if _eh_saldo(descricao) or tipo not in ("credito", "debito"):
            continue

        valor = _valor(campo("Valor"))
        if valor == 0:
            continue

        identificador = campo("ID")
        linhas.append(
            LinhaExtrato(
                data=_data_csv(campo("DataTransacao"), campo("Data")),
                valor=abs(valor),
                credito=tipo == "credito" and valor > 0,
                descricao=descricao,
                identificador=(
                    identificador if identificador and identificador != "0" else None
                ),
            )
        )

    if not linhas and cabecalho is None and "Titulo" not in texto:
        raise ExtratoInvalidoError("CSV sem a tabela de lançamentos da Ailos")
    return linhas


def _data_csv(instante: str, contabil: str) -> datetime:
    """Prefere `DataTransacao` (o instante real); cai na data contábil."""
    for texto, formato in (
        (instante, "%Y-%m-%d %H:%M:%S"),
        (contabil, "%d/%m/%Y %H:%M:%S"),
        (contabil, "%d/%m/%Y"),
    ):
        if texto:
            try:
                return datetime.strptime(texto, formato).replace(tzinfo=BRASILIA)
            except ValueError:
                continue
    raise ExtratoInvalidoError(f"Data ilegível no CSV: {instante or contabil!r}")
