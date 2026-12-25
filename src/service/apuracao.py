"""Métodos de apuração de voto por ordem de preferência.

Lógica pura: recebe as cédulas e devolve o resultado. Não conhece banco nem
ORM, o que deixa cada método testável isolado.

Uma cédula é a lista de opções na ordem em que o membro as classificou —
a primeira posição é a preferida. Cédulas podem ser parciais: ninguém é
obrigado a ordenar todas as opções.

Os quatro métodos, do mais simples ao mais complexo:

- `primeira_escolha`: conta só o topo de cada cédula. Rápido de entender,
  mas pode eleger algo que a maioria rejeita.
- `borda`: cada posição vale pontos. Favorece consenso, mas é sensível a
  quantas opções existem.
- `eliminacao_sucessiva`: elimina a menos votada e redistribui, até alguém
  passar de 50%. É o voto em dois turnos, automatizado.
- `condorcet`: compara todas as opções par a par. Vence quem ganha de todas
  as outras. Pode não existir vencedor (paradoxo), e aí cai para Borda.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from typing import Hashable, Sequence

PRIMEIRA_ESCOLHA = "primeira_escolha"
BORDA = "borda"
ELIMINACAO_SUCESSIVA = "eliminacao_sucessiva"
CONDORCET = "condorcet"

METODOS = (PRIMEIRA_ESCOLHA, BORDA, ELIMINACAO_SUCESSIVA, CONDORCET)

Opcao = Hashable
Cedula = Sequence[Opcao]


@dataclass(frozen=True)
class Apuracao:
    vencedora: Opcao | None
    placar: dict[Opcao, int]
    empatadas: list[Opcao] = field(default_factory=list)
    observacao: str = ""


def _decidir(placar: dict[Opcao, int], observacao: str = "") -> Apuracao:
    """Maior pontuação vence; se houver empate no topo, ninguém vence."""
    if not placar:
        return Apuracao(None, {}, [], "sem opções")

    melhor = max(placar.values())
    if melhor == 0:
        return Apuracao(None, placar, sorted(placar, key=str), "ninguém pontuou")

    lideres = [opcao for opcao, pontos in placar.items() if pontos == melhor]

    if len(lideres) > 1:
        return Apuracao(None, placar, lideres, observacao or "empate no topo")
    return Apuracao(lideres[0], placar, [], observacao)


def primeira_escolha(cedulas: list[Cedula], opcoes: list[Opcao]) -> Apuracao:
    placar = {opcao: 0 for opcao in opcoes}
    for cedula in cedulas:
        if cedula and cedula[0] in placar:
            placar[cedula[0]] += 1
    return _decidir(placar)


def borda(cedulas: list[Cedula], opcoes: list[Opcao]) -> Apuracao:
    """Numa lista de n opções, a 1ª vale n pontos e a última vale 1.

    A última classificada vale 1, e não 0, de propósito: assim ser
    classificada em último ainda é melhor do que não ser classificada.
    """
    total = len(opcoes)
    placar = {opcao: 0 for opcao in opcoes}
    for cedula in cedulas:
        for posicao, opcao in enumerate(cedula):
            if opcao in placar:
                placar[opcao] += total - posicao
    return _decidir(placar)


def eliminacao_sucessiva(cedulas: list[Cedula], opcoes: list[Opcao]) -> Apuracao:
    """Turnos sucessivos: elimina a última colocada e redistribui a cédula.

    Para quando alguém passa de metade dos votos válidos do turno, ou quando
    não dá mais para eliminar ninguém sem zerar a disputa.
    """
    ativas = set(opcoes)
    rodada = 0

    while ativas:
        rodada += 1
        placar = {opcao: 0 for opcao in ativas}
        validas = 0
        for cedula in cedulas:
            # A cédula vale para a primeira preferência que ainda está viva.
            preferida = next((o for o in cedula if o in ativas), None)
            if preferida is not None:
                placar[preferida] += 1
                validas += 1

        if validas == 0:
            return Apuracao(
                None, placar, sorted(ativas, key=str), "nenhuma cédula válida"
            )

        melhor = max(placar.values())
        if melhor * 2 > validas:
            vencedora = next(o for o, p in placar.items() if p == melhor)
            return Apuracao(vencedora, placar, [], f"decidido no turno {rodada}")

        if len(ativas) <= 2:
            # Sem maioria com duas na disputa, é empate de verdade.
            lideres = [o for o, p in placar.items() if p == melhor]
            if len(lideres) > 1:
                return Apuracao(None, placar, lideres, "empate no turno final")
            return Apuracao(lideres[0], placar, [], f"decidido no turno {rodada}")

        pior = min(placar.values())
        eliminadas = {o for o, p in placar.items() if p == pior}
        if len(eliminadas) == len(ativas):
            return Apuracao(
                None, placar, sorted(ativas, key=str), "todas empatadas"
            )
        ativas -= eliminadas

    return Apuracao(None, {}, [], "sem opções")


def _confrontos(cedulas: list[Cedula], opcoes: list[Opcao]) -> dict:
    """Quantas cédulas preferem A a B, para cada par."""
    vitorias: dict = defaultdict(int)
    for cedula in cedulas:
        ordem = {opcao: posicao for posicao, opcao in enumerate(cedula)}
        for a, b in combinations(opcoes, 2):
            # Quem não foi classificado perde para quem foi.
            pos_a = ordem.get(a)
            pos_b = ordem.get(b)
            if pos_a == pos_b:
                continue
            if pos_b is None or (pos_a is not None and pos_a < pos_b):
                vitorias[(a, b)] += 1
            else:
                vitorias[(b, a)] += 1
    return vitorias


def condorcet(cedulas: list[Cedula], opcoes: list[Opcao]) -> Apuracao:
    """Vence quem ganha de todas as outras no confronto direto.

    Quando o resultado é circular (A>B, B>C, C>A) não existe vencedor de
    Condorcet. Nesse caso cai para Borda, e a observação registra isso.
    """
    vitorias = _confrontos(cedulas, opcoes)

    # Placar = de quantas adversárias cada opção ganha.
    placar = {opcao: 0 for opcao in opcoes}
    for a, b in combinations(opcoes, 2):
        if vitorias[(a, b)] > vitorias[(b, a)]:
            placar[a] += 1
        elif vitorias[(b, a)] > vitorias[(a, b)]:
            placar[b] += 1

    vence_todas = [o for o in opcoes if placar[o] == len(opcoes) - 1]
    if len(vence_todas) == 1:
        return Apuracao(vence_todas[0], placar, [], "vencedor de Condorcet")

    alternativa = borda(cedulas, opcoes)
    return Apuracao(
        alternativa.vencedora,
        alternativa.placar,
        alternativa.empatadas,
        "sem vencedor de Condorcet; apurado por Borda",
    )


_POR_METODO = {
    PRIMEIRA_ESCOLHA: primeira_escolha,
    BORDA: borda,
    ELIMINACAO_SUCESSIVA: eliminacao_sucessiva,
    CONDORCET: condorcet,
}


def apurar(metodo: str, cedulas: list[Cedula], opcoes: list[Opcao]) -> Apuracao:
    if metodo not in _POR_METODO:
        raise ValueError(f"Método de apuração desconhecido: {metodo}")
    if not opcoes:
        return Apuracao(None, {}, [], "sem opções")
    return _POR_METODO[metodo](cedulas, opcoes)
