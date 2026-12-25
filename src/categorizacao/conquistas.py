"""Conquistas de quem categoriza. Funções puras: nada de banco aqui.

Contam as categorizações feitas PELA PESSOA (TRANSACAO.categorizada_por),
em qualquer conta. O "mês impecável" olha as contas dela.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta


@dataclass(frozen=True)
class Conquista:
    id: str
    titulo: str
    descricao: str
    icone: str
    conquistada: bool


MARCOS = (
    (1, "primeira", "Primeira etiqueta", "Categorizou o primeiro lançamento.", "etiqueta"),
    (25, "pegando_o_jeito", "Pegando o jeito", "25 lançamentos categorizados.", "estrela"),
    (100, "organizador", "Organizador", "100 lançamentos categorizados.", "cofrinho"),
    (500, "mestre", "Mestre das categorias", "500 lançamentos categorizados.", "grafico"),
)
SEMANAS_SEGUIDAS = 4
VARIEDADE = 10
MINIMO_DO_MES = 5


def semanas_seguidas(dias: list[datetime], hoje: date) -> int:
    """Semanas (ISO) seguidas com alguma categorização, terminando nesta ou na anterior."""
    semanas = {d.date().isocalendar()[:2] for d in dias}
    atual = hoje
    if atual.isocalendar()[:2] not in semanas:
        atual -= timedelta(days=7)
    seguidas = 0
    while atual.isocalendar()[:2] in semanas:
        seguidas += 1
        atual -= timedelta(days=7)
    return seguidas


def calcular(
    total: int, dias: list[datetime], categorias_distintas: int, mes_impecavel: bool, hoje: date
) -> list[Conquista]:
    lista = [
        Conquista(id_, titulo, descricao, icone, total >= minimo)
        for minimo, id_, titulo, descricao, icone in MARCOS
    ]
    lista += [
        Conquista(
            "sequencia", "Constância", f"Categorizou em {SEMANAS_SEGUIDAS} semanas seguidas.",
            "raio", semanas_seguidas(dias, hoje) >= SEMANAS_SEGUIDAS,
        ),
        Conquista(
            "colecionador", "Colecionador", f"Usou {VARIEDADE} categorias diferentes.",
            "presente", categorias_distintas >= VARIEDADE,
        ),
        Conquista(
            "mes_impecavel", "Mês impecável",
            f"Deixou um mês de uma conta com todos os lançamentos categorizados (mínimo {MINIMO_DO_MES}).",
            "coracao", mes_impecavel,
        ),
    ]
    return lista
