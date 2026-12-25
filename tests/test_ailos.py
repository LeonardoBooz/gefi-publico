"""Leitor de extrato da Ailos. Sem banco de dados: só bytes -> linhas."""

from decimal import Decimal
from uuid import uuid4

import pytest

from src.integracoes.importadores import ailos
from src.integracoes.importadores.extrato import (
    ExtratoInvalidoError,
    digitais_do_extrato,
)
from tests.extratos_ailos import CSV, OFX


@pytest.fixture(params=["ofx", "csv"])
def extrato(request):
    texto = OFX if request.param == "ofx" else CSV
    return ailos.ler(texto.encode("cp1252"))


def test_reconhece_o_formato():
    assert ailos.ler(OFX.encode()).formato == "ofx"
    assert ailos.ler(CSV.encode()).formato == "csv"


def test_saldo_anterior_nao_vira_lancamento(extrato):
    assert all("SALDO" not in linha.descricao for linha in extrato.linhas)
    assert len(extrato.linhas) == 4


def test_virgula_decimal_e_sentido(extrato):
    aplicacao = extrato.linhas[0]
    assert aplicacao.valor == Decimal("500.25")
    assert aplicacao.credito is True
    assert all(not linha.credito for linha in extrato.linhas[1:])


def test_saldo_fecha_com_o_do_arquivo(extrato):
    """Saldo anterior + entradas - saídas = saldo final declarado."""
    entradas = sum(l.valor for l in extrato.linhas if l.credito)
    saidas = sum(l.valor for l in extrato.linhas if not l.credito)
    assert Decimal("1000") + entradas - saidas == Decimal("1290.5")


def test_fitid_vazio_ou_zero_nao_e_identificador(extrato):
    assert extrato.linhas[0].identificador is None
    assert extrato.linhas[-1].identificador == "3500000001"


def test_horario_de_brasilia(extrato):
    pix = extrato.linhas[-1]
    assert pix.data.utcoffset().total_seconds() == -3 * 3600
    assert (pix.data.hour, pix.data.minute) == (20, 26)


def test_csv_usa_o_instante_e_nao_a_data_contabil():
    """O PIX da noite de 10/11 tem data contábil 11/11 no CSV."""
    pix = ailos.ler(CSV.encode()).linhas[-1]
    assert pix.data.day == 10


def test_ofx_e_csv_do_mesmo_extrato_geram_as_mesmas_digitais():
    """Importar o CSV depois do OFX do mesmo mês não pode duplicar nada."""
    conta = uuid4()
    do_ofx = digitais_do_extrato(conta, "ailos", ailos.ler(OFX.encode()).linhas)
    do_csv = digitais_do_extrato(conta, "ailos", ailos.ler(CSV.encode()).linhas)
    assert do_ofx == do_csv


def test_linhas_identicas_no_mesmo_arquivo_sao_duas_compras(extrato):
    """Dois cafés iguais no mesmo minuto: duas digitais diferentes."""
    digitais = digitais_do_extrato(uuid4(), "ailos", extrato.linhas)
    assert len(set(digitais)) == len(digitais)


def test_acentos_em_cp1252():
    texto = OFX.replace("CAFE DA ESQUINA", "PADARIA SÃO JOÃO")
    linhas = ailos.ler(texto.encode("cp1252")).linhas
    assert linhas[1].descricao == "CARTAO DEBITO - PADARIA SÃO JOÃO"


def test_arquivo_que_nao_e_extrato():
    with pytest.raises(ExtratoInvalidoError):
        ailos.ler(b"%PDF-1.7 qualquer coisa")
