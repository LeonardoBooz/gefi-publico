"""Leitor de extrato da conta do Nubank. Sem banco de dados: só bytes -> linhas."""

import base64
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.integracoes.importadores import nubank
from src.integracoes.importadores.extrato import ExtratoInvalidoError, digitais_do_extrato
from src.integracoes.importadores.ofx import BRASILIA
from tests.extratos_ailos import OFX as OFX_AILOS
from tests.extratos_nubank import CSV, CSV_VAZIO, OFX, OFX_VAZIO


@pytest.fixture(params=["ofx", "csv"])
def extrato(request):
    return nubank.ler((OFX if request.param == "ofx" else CSV).encode())


def test_reconhece_o_formato():
    assert nubank.ler(OFX.encode()).formato == "ofx"
    assert nubank.ler(CSV.encode()).formato == "csv"


def test_le_as_tres_movimentacoes(extrato):
    entrada, mercado, aluguel = extrato.linhas

    assert (entrada.valor, entrada.credito) == (Decimal("2500.00"), True)
    assert (mercado.valor, mercado.credito) == (Decimal("89.90"), False)
    assert mercado.descricao == "Compra no débito - MERCADO DO BAIRRO"
    # Vírgula dentro da descrição (entre aspas no CSV) não quebra a linha.
    assert aluguel.descricao.endswith(", aluguel")
    assert aluguel.data == datetime(2026, 11, 20, tzinfo=BRASILIA)
    assert aluguel.identificador == "6912a1f0-0000-4000-8000-000000000003"


def test_saldo_e_rendimento_informativo_nao_viram_lancamento():
    assert len(nubank.ler(OFX.encode()).linhas) == 3


def test_ofx_e_csv_do_mesmo_mes_tem_as_mesmas_digitais():
    conta = uuid4()
    do_ofx = digitais_do_extrato(conta, "nubank", nubank.ler(OFX.encode()).linhas)
    do_csv = digitais_do_extrato(conta, "nubank", nubank.ler(CSV.encode()).linhas)

    assert do_ofx == do_csv


@pytest.mark.parametrize("texto", [CSV_VAZIO, OFX_VAZIO])
def test_mes_sem_movimentacao_e_extrato_valido(texto):
    assert nubank.ler(texto.encode()).linhas == []


def test_ofx_de_outro_banco_e_recusado():
    with pytest.raises(ExtratoInvalidoError, match="outro banco"):
        nubank.ler(OFX.replace("<FID>260</FID>", "<FID>341</FID>").replace("0260", "0341").encode())


@pytest.mark.parametrize(
    "bruto",
    [b"%PDF-1.7 qualquer coisa", "Conta;Titular\n1;Fulano".encode(), "caf\xe9".encode("cp1252")],
)
def test_arquivo_que_nao_e_do_nubank(bruto):
    with pytest.raises(ExtratoInvalidoError):
        nubank.ler(bruto)


def test_ofx_da_ailos_sem_codigo_de_banco_nao_quebra():
    # O OFX da Ailos não traz FID/BANKID: não dá para recusar pelo código,
    # e ele é lido pelas regras do padrão. A escolha do banco é da pessoa.
    assert nubank.ler(OFX_AILOS.encode()).formato == "ofx"


def test_importa_pela_api_sem_duplicar_entre_formatos(client, autenticado):
    conta = client.post("/contas/", json={"nome": "Conta Nubank"}).json()

    def importar(texto, nome):
        corpo = {"banco": "nubank", "nome_arquivo": nome, "conteudo": base64.b64encode(texto.encode()).decode()}
        return client.post(f"/contas/{conta['id']}/importacoes", json=corpo)

    primeira = importar(OFX, "nu.ofx")
    assert primeira.status_code == 201, primeira.text
    segunda = importar(CSV, "nu.csv")
    assert segunda.status_code == 201, segunda.text

    lancamentos = client.get(f"/transacoes/?conta_id={conta['id']}").json()
    assert len(lancamentos) == 3
