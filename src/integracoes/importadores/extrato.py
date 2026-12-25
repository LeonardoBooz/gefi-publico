"""Apoio à importação de extrato, comum a todos os bancos.

Cada banco tem seu leitor (ver `bancos.py`), que transforma os bytes do
arquivo numa lista de `LinhaExtrato`. Daqui para frente o caminho é o
mesmo para todos: impressão digital, conferência de duplicadas, gravação
com `origem = importada`.

A duplicação é barrada em duas camadas:

1. `hash_do_arquivo`: o mesmo arquivo, byte a byte, não entra duas vezes
   para o mesmo usuário (ARQUIVO_IMPORTADO).
2. `impressao_digital`: a mesma LINHA não entra duas vezes na mesma conta,
   venha de que arquivo vier — períodos sobrepostos, OFX depois do CSV do
   mesmo mês, outro membro importando o mesmo extrato.
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


class ExtratoInvalidoError(ValueError):
    """O arquivo não é um extrato que este leitor entenda."""


@dataclass(frozen=True)
class LinhaExtrato:
    """Uma movimentação lida do arquivo, já normalizada.

    `valor` é sempre positivo; o sentido está em `credito`. `identificador`
    é o id que o próprio banco dá à linha, quando dá (FITID no OFX).
    """

    data: datetime
    valor: Decimal
    credito: bool
    descricao: str
    identificador: str | None = None


@dataclass(frozen=True)
class ExtratoLido:
    formato: str
    linhas: list[LinhaExtrato]


def hash_do_arquivo(bruto: bytes) -> str:
    """SHA-256 dos bytes exatamente como chegaram.

    Dos bytes, e não do conteúdo interpretado: é a resposta mais barata e
    sem ambiguidade para "este arquivo já veio?". O que for igual em
    significado mas diferente em bytes cai na segunda camada, a das linhas.
    """
    return hashlib.sha256(bruto).hexdigest()


def impressao_digital(
    conta_id: UUID,
    data_efetivacao: datetime,
    valor: Decimal,
    credito: bool,
    descricao: str,
    identificador_do_banco: str | None = None,
    ocorrencia: int = 0,
) -> str:
    """Identifica uma linha de extrato de forma estável entre importações.

    Quando o arquivo traz um identificador próprio (o FITID do OFX, por
    exemplo), ele manda — é mais confiável que qualquer heurística. Sem
    ele, combinamos os campos que a linha sempre tem.

    `ocorrencia` separa linhas idênticas DENTRO do mesmo arquivo: dois
    cafés de R$ 8 no mesmo dia são duas compras, e sem o contador a
    segunda seria descartada como duplicada da primeira. Zero não entra no
    cálculo, para não mudar a digital das linhas que já existem.

    A conta entra no cálculo porque a unicidade em TRANSACAO é global: a
    mesma compra em duas contas diferentes são dois lançamentos legítimos.
    """
    if identificador_do_banco:
        base = f"{conta_id}|banco:{identificador_do_banco}"
    else:
        base = "|".join(
            [
                str(conta_id),
                data_efetivacao.date().isoformat(),
                f"{Decimal(valor):.5f}",
                "C" if credito else "D",
                " ".join(descricao.split()).lower(),
            ]
        )
    if ocorrencia:
        base = f"{base}|#{ocorrencia}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def digitais_do_extrato(
    conta_id: UUID, banco: str, linhas: list[LinhaExtrato]
) -> list[str]:
    """A digital de cada linha, na ordem, já numerando as repetidas."""
    vistas: dict[str, int] = {}
    digitais = []
    for linha in linhas:
        identificador = (
            f"{banco}:{linha.identificador}" if linha.identificador else None
        )
        base = impressao_digital(
            conta_id,
            linha.data,
            linha.valor,
            linha.credito,
            linha.descricao,
            identificador,
        )
        ocorrencia = vistas.get(base, 0)
        vistas[base] = ocorrencia + 1
        digitais.append(
            base
            if ocorrencia == 0
            else impressao_digital(
                conta_id,
                linha.data,
                linha.valor,
                linha.credito,
                linha.descricao,
                identificador,
                ocorrencia,
            )
        )
    return digitais
