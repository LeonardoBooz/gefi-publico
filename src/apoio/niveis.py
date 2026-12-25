"""Níveis e conquistas de quem apoia. Funções puras: nada de banco aqui.

O nível vem do TOTAL apoiado, não do maior apoio: dez cafés valem o mesmo
que um almoço. Os valores nunca aparecem para os outros; o que aparece é
o nível, e só para quem escolheu ser reconhecido.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class Nivel:
    id: str
    nome: str
    a_partir_de: Decimal
    descricao: str


NIVEIS = (
    Nivel("cofrinho", "Cofrinho", Decimal("1"), "Deu o primeiro passo para manter o Gefi no ar."),
    Nivel("poupador", "Poupador", Decimal("25"), "Apoio que já paga um mês de servidor."),
    Nivel("investidor", "Investidor", Decimal("100"), "Aposta de verdade no futuro do Gefi."),
    Nivel("patrono", "Patrono", Decimal("500"), "Quem segura o projeto nas costas. Obrigado!"),
)

PIONEIROS = 100


@dataclass(frozen=True)
class Conquista:
    id: str
    titulo: str
    descricao: str
    conquistada: bool


def nivel_de(total: Decimal) -> Nivel | None:
    atual = None
    for nivel in NIVEIS:
        if total >= nivel.a_partir_de:
            atual = nivel
    return atual


def proximo(total: Decimal) -> Nivel | None:
    return next((n for n in NIVEIS if total < n.a_partir_de), None)


def conquistas(
    aprovados: list[tuple[Decimal, datetime]], posicao: int | None
) -> list[Conquista]:
    """`aprovados`: (valor, quando) de cada apoio confirmado.

    `posicao`: ordem de chegada da pessoa entre todos que já apoiaram
    (1 = primeiro), ou None se ainda não apoiou.
    """
    meses = {(quando.year, quando.month) for _, quando in aprovados}
    return [
        Conquista("primeiro", "Primeiro apoio", "Fez o primeiro apoio ao Gefi.", bool(aprovados)),
        Conquista(
            "pioneiro",
            "Pioneiro",
            f"Esteve entre as {PIONEIROS} primeiras pessoas a apoiar.",
            posicao is not None and posicao <= PIONEIROS,
        ),
        Conquista("fiel", "Fiel", "Apoiou em três meses diferentes.", len(meses) >= 3),
        Conquista(
            "generoso",
            "Generoso",
            "Fez um apoio de R$ 50 ou mais de uma vez só.",
            any(valor >= 50 for valor, _ in aprovados),
        ),
    ]
