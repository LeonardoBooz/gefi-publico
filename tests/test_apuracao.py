"""Métodos de apuração. Lógica pura: sem banco, sem fixtures."""

import pytest

from src.service.apuracao import (
    BORDA,
    CONDORCET,
    ELIMINACAO_SUCESSIVA,
    METODOS,
    PRIMEIRA_ESCOLHA,
    apurar,
)

CAFETEIRA, TECLADO, BRINDE = "cafeteira", "teclado", "brinde"
OPCOES = [CAFETEIRA, TECLADO, BRINDE]


# --- primeira escolha ---------------------------------------------------


def test_primeira_escolha_conta_so_o_topo():
    cedulas = [
        [CAFETEIRA, TECLADO],
        [CAFETEIRA, BRINDE],
        [TECLADO, CAFETEIRA],
    ]

    resultado = apurar(PRIMEIRA_ESCOLHA, cedulas, OPCOES)

    assert resultado.vencedora == CAFETEIRA
    assert resultado.placar == {CAFETEIRA: 2, TECLADO: 1, BRINDE: 0}


def test_primeira_escolha_empate_nao_elege():
    cedulas = [[CAFETEIRA], [TECLADO]]

    resultado = apurar(PRIMEIRA_ESCOLHA, cedulas, OPCOES)

    assert resultado.vencedora is None
    assert sorted(resultado.empatadas) == [CAFETEIRA, TECLADO]


# --- Borda --------------------------------------------------------------


def test_borda_premia_consenso_e_nao_so_o_topo():
    """Polarizados empatam com o consenso: teclado nunca é o preferido,
    mas é a segunda opção de todos."""
    cedulas = [
        [CAFETEIRA, TECLADO, BRINDE],
        [CAFETEIRA, TECLADO, BRINDE],
        [BRINDE, TECLADO, CAFETEIRA],
        [BRINDE, TECLADO, CAFETEIRA],
    ]

    resultado = apurar(BORDA, cedulas, OPCOES)

    # cafeteira 3+3+1+1=8, brinde 1+1+3+3=8, teclado 2*4=8
    assert resultado.placar == {CAFETEIRA: 8, TECLADO: 8, BRINDE: 8}
    assert resultado.vencedora is None


def test_borda_vencedor_por_pontos():
    cedulas = [
        [CAFETEIRA, TECLADO, BRINDE],
        [TECLADO, CAFETEIRA, BRINDE],
        [TECLADO, CAFETEIRA, BRINDE],
    ]

    resultado = apurar(BORDA, cedulas, OPCOES)

    assert resultado.vencedora == TECLADO
    assert resultado.placar == {TECLADO: 8, CAFETEIRA: 7, BRINDE: 3}


def test_borda_ignora_opcao_nao_classificada():
    cedulas = [[CAFETEIRA], [CAFETEIRA]]

    resultado = apurar(BORDA, cedulas, OPCOES)

    assert resultado.vencedora == CAFETEIRA
    assert resultado.placar[TECLADO] == 0
    assert resultado.placar[BRINDE] == 0


# --- eliminação sucessiva -----------------------------------------------


def test_eliminacao_maioria_no_primeiro_turno():
    cedulas = [[CAFETEIRA], [CAFETEIRA], [CAFETEIRA], [TECLADO]]

    resultado = apurar(ELIMINACAO_SUCESSIVA, cedulas, OPCOES)

    assert resultado.vencedora == CAFETEIRA
    assert "turno 1" in resultado.observacao


# 4 votos na cafeteira, 3 no teclado, 2 no brinde com teclado em segundo.
# Brinde cai, seus 2 votos migram para o teclado, que fecha 5 de 9.
DISPUTA_COM_VIRADA = (
    [[CAFETEIRA]] * 4 + [[TECLADO]] * 3 + [[BRINDE, TECLADO]] * 2
)


def test_eliminacao_redistribui_o_voto_do_eliminado():
    resultado = apurar(ELIMINACAO_SUCESSIVA, DISPUTA_COM_VIRADA, OPCOES)

    assert resultado.vencedora == TECLADO
    assert "turno 2" in resultado.observacao


def test_eliminacao_difere_de_primeira_escolha():
    """Mesmas cédulas, vencedores diferentes — por isso o método importa.

    Na primeira escolha vence quem tem mais votos de topo. Na eliminação,
    a segunda preferência de quem foi eliminado vira desempate.
    """
    por_topo = apurar(PRIMEIRA_ESCOLHA, DISPUTA_COM_VIRADA, OPCOES)
    por_eliminacao = apurar(ELIMINACAO_SUCESSIVA, DISPUTA_COM_VIRADA, OPCOES)

    assert por_topo.vencedora == CAFETEIRA
    assert por_eliminacao.vencedora == TECLADO


def test_eliminacao_empate_no_turno_final():
    cedulas = [[CAFETEIRA], [TECLADO]]

    resultado = apurar(ELIMINACAO_SUCESSIVA, cedulas, [CAFETEIRA, TECLADO])

    assert resultado.vencedora is None
    assert sorted(resultado.empatadas) == [CAFETEIRA, TECLADO]


# --- Condorcet ----------------------------------------------------------


def test_condorcet_elege_quem_ganha_de_todas():
    cedulas = [
        [TECLADO, CAFETEIRA, BRINDE],
        [CAFETEIRA, TECLADO, BRINDE],
        [TECLADO, BRINDE, CAFETEIRA],
    ]

    resultado = apurar(CONDORCET, cedulas, OPCOES)

    assert resultado.vencedora == TECLADO
    assert resultado.observacao == "vencedor de Condorcet"


def test_condorcet_cai_para_borda_no_paradoxo():
    """Ciclo clássico A>B>C, B>C>A, C>A>B: ninguém ganha de todas."""
    cedulas = [
        [CAFETEIRA, TECLADO, BRINDE],
        [TECLADO, BRINDE, CAFETEIRA],
        [BRINDE, CAFETEIRA, TECLADO],
    ]

    resultado = apurar(CONDORCET, cedulas, OPCOES)

    assert "sem vencedor de Condorcet" in resultado.observacao


# --- bordas comuns a todos ----------------------------------------------


@pytest.mark.parametrize("metodo", METODOS)
def test_sem_cedulas_ninguem_vence(metodo):
    resultado = apurar(metodo, [], OPCOES)

    assert resultado.vencedora is None


@pytest.mark.parametrize("metodo", METODOS)
def test_sem_opcoes_nao_quebra(metodo):
    resultado = apurar(metodo, [], [])

    assert resultado.vencedora is None


@pytest.mark.parametrize("metodo", METODOS)
def test_opcao_unica_vence(metodo):
    resultado = apurar(metodo, [[CAFETEIRA], [CAFETEIRA]], [CAFETEIRA])

    assert resultado.vencedora == CAFETEIRA


@pytest.mark.parametrize("metodo", METODOS)
def test_cedula_com_opcao_inexistente_e_ignorada(metodo):
    resultado = apurar(metodo, [[CAFETEIRA, "fantasma"]], [CAFETEIRA, TECLADO])

    assert resultado.vencedora == CAFETEIRA


def test_metodo_desconhecido_falha_alto():
    with pytest.raises(ValueError, match="desconhecido"):
        apurar("inventado", [[CAFETEIRA]], OPCOES)


def test_default_do_model_e_um_metodo_valido():
    """models.py guarda o padrão como string solta para não importar do
    service; este teste impede que os dois lados se separem."""
    from src.orm.models import RegraDecisao

    padrao = RegraDecisao.__table__.c.metodo_apuracao.default.arg

    assert padrao in METODOS
