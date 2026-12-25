"""Impressão digital de linha de extrato.

É o que impede que reimportar o mesmo arquivo duplique o saldo.
"""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from src.integracoes.importadores.extrato import impressao_digital

CONTA = uuid4()
DATA = datetime(2026, 9, 1, 10, 0, tzinfo=timezone.utc)


def digital(**mudancas):
    base = {
        "conta_id": CONTA,
        "data_efetivacao": DATA,
        "valor": Decimal("150.00"),
        "credito": False,
        "descricao": "MERCADO CENTRAL",
    }
    return impressao_digital(**{**base, **mudancas})


def test_mesma_linha_gera_a_mesma_digital():
    assert digital() == digital()


def test_valor_diferente_gera_digital_diferente():
    assert digital() != digital(valor=Decimal("150.01"))


def test_sentido_diferente_gera_digital_diferente():
    """Crédito e débito de mesmo valor no mesmo dia não são a mesma linha."""
    assert digital() != digital(credito=True)


def test_conta_diferente_gera_digital_diferente():
    """A mesma compra em duas contas são dois lançamentos legítimos."""
    assert digital() != digital(conta_id=uuid4())


def test_descricao_ignora_espacos_e_caixa():
    """Layouts de PDF variam o espaçamento entre importações."""
    assert digital() == digital(descricao="  mercado   central ")


def test_hora_nao_entra_no_calculo():
    """Extrato costuma trazer só a data; a hora varia conforme o parser."""
    outra_hora = DATA.replace(hour=23, minute=59)

    assert digital() == digital(data_efetivacao=outra_hora)


def test_dia_diferente_gera_digital_diferente():
    assert digital() != digital(data_efetivacao=DATA.replace(day=2))


def test_identificador_do_banco_manda_quando_existe():
    """Com FITID do OFX, mudanças na descrição não criam linha nova."""
    com_id = digital(identificador_do_banco="FITID-123")
    mesmo_id_outra_descricao = digital(
        identificador_do_banco="FITID-123", descricao="OUTRA COISA"
    )

    assert com_id == mesmo_id_outra_descricao
    assert com_id != digital()


def test_identificadores_do_banco_distintos_nao_colidem():
    assert digital(identificador_do_banco="A") != digital(
        identificador_do_banco="B"
    )
