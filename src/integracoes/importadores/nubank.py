"""Leitor de extrato da conta do Nubank.

O app exporta a conta em OFX e CSV (o PDF fica de fora pelo mesmo motivo
da Ailos: é feito para gente). Particularidades, conferidas nos arquivos
reais:

- O OFX segue o padrão: UTF-8, ponto decimal, tags COM fechamento
  (`<CODE>0</CODE>`), FITID em toda linha. O banco vem em `<FID>260</FID>`
  / `<BANKID>0260</BANKID>`, o que permite recusar o OFX de outro banco.
- A descrição está em `<MEMO>` ("Transferência enviada pelo Pix - ...").
- `DTPOSTED` traz só a data (hora 000000). O CSV também: `05/11/2026`. As
  duas leituras dão o mesmo instante, meia-noite em Brasília.
- O CSV é `Data,Valor,Identificador,Descrição`, com vírgula separando e
  ponto decimal; descrição com vírgula vem entre aspas. O `Identificador`
  é o mesmo FITID do OFX: importar os dois formatos do mesmo mês não
  duplica nada.
- Mês sem movimentação: o CSV vem só com o cabeçalho e o OFX sem nenhum
  `<STMTTRN>`. É um extrato válido, com zero lançamentos.
- O saldo e o "RENDIMENTO LIQUIDO" do OFX são informativos (BALLIST), não
  lançamentos: o rendimento que cai na conta aparece como linha própria.
"""

import csv
import io
import re
from datetime import datetime

from src.integracoes.importadores import ofx
from src.integracoes.importadores.extrato import (
    ExtratoInvalidoError,
    ExtratoLido,
    LinhaExtrato,
)

CODIGO = "260"
_CABECALHO_CSV = ("data", "valor", "identificador")
_CODIGO_OFX = re.compile(r"<(?:FID|BANKID)>\s*0*(\d+)", re.IGNORECASE)


def ler(bruto: bytes) -> ExtratoLido:
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtratoInvalidoError(
            "Este arquivo não parece um extrato do Nubank (o Nubank exporta em UTF-8)."
        ) from exc

    if ofx.eh_ofx(texto):
        return ExtratoLido(formato="ofx", linhas=_ler_ofx(texto))
    primeira = texto.lstrip().split("\n", 1)[0].strip().lower()
    if tuple(c.strip() for c in primeira.split(",")[:3]) == _CABECALHO_CSV:
        return ExtratoLido(formato="csv", linhas=_ler_csv(texto))

    raise ExtratoInvalidoError(
        "Este arquivo não parece um extrato da conta do Nubank. No app, peça o "
        "extrato em OFX ou CSV e envie o arquivo sem alterar."
    )


def _descricao(texto: str) -> str:
    return " ".join(texto.split())


def _ler_ofx(texto: str) -> list[LinhaExtrato]:
    codigos = set(_CODIGO_OFX.findall(texto))
    if codigos and CODIGO not in codigos:
        raise ExtratoInvalidoError(
            "Este OFX é de outro banco. Escolha o banco certo antes de enviar."
        )

    linhas = []
    for bloco in ofx.BLOCO.findall(texto):
        campos = ofx.campos(bloco)
        if "TRNAMT" not in campos or "DTPOSTED" not in campos:
            raise ExtratoInvalidoError("Lançamento sem valor ou sem data no OFX")
        quantia = ofx.valor(campos["TRNAMT"])
        if quantia == 0:
            continue
        linhas.append(
            LinhaExtrato(
                data=ofx.data(campos["DTPOSTED"]),
                valor=abs(quantia),
                # O sinal manda: o Nubank marca entrada como CREDIT, mas um
                # estorno pode vir com outro tipo e valor positivo.
                credito=quantia > 0,
                descricao=_descricao(campos.get("MEMO") or campos.get("NAME", "")),
                identificador=campos.get("FITID") or None,
            )
        )
    return linhas


def _ler_csv(texto: str) -> list[LinhaExtrato]:
    leitor = csv.reader(io.StringIO(texto))
    cabecalho = [c.strip().lower() for c in next(leitor)]
    try:
        i_data, i_valor, i_id = (cabecalho.index(n) for n in _CABECALHO_CSV)
    except ValueError as exc:
        raise ExtratoInvalidoError("CSV do Nubank sem as colunas esperadas") from exc
    # "Descrição", mas sem depender do acento ter sobrevivido.
    i_desc = next((i for i, n in enumerate(cabecalho) if n.startswith("descri")), None)

    linhas = []
    for registro in leitor:
        if not any(c.strip() for c in registro):
            continue
        if len(registro) <= max(i_data, i_valor, i_id):
            raise ExtratoInvalidoError("Linha incompleta no CSV do Nubank")
        quantia = ofx.valor(registro[i_valor])
        if quantia == 0:
            continue
        try:
            quando = datetime.strptime(registro[i_data].strip(), "%d/%m/%Y")
        except ValueError as exc:
            raise ExtratoInvalidoError(f"Data ilegível no CSV: {registro[i_data]!r}") from exc
        descricao = registro[i_desc] if i_desc is not None and i_desc < len(registro) else ""
        linhas.append(
            LinhaExtrato(
                data=quando.replace(tzinfo=ofx.BRASILIA),
                valor=abs(quantia),
                credito=quantia > 0,
                descricao=_descricao(descricao),
                identificador=registro[i_id].strip() or None,
            )
        )
    return linhas
