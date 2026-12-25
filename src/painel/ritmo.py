"""O ritmo do ano: de onde sai toda projeção do Gefi.

Uma regra só, usada pelo painel, pelo plano por categoria e pelos avisos do
sino, para os três sempre darem o mesmo número:

- ano fechado: o que aconteceu;
- ano corrente: o que aconteceu até agora + a média dos meses já fechados
  para cada mês que falta (em janeiro, sem mês fechado, vale o próprio
  janeiro até aqui);
- ano seguinte: o ritmo atual (a mesma média) nos doze meses.
"""

from datetime import date
from decimal import Decimal

ZERO = Decimal(0)


def _media(por_mes: dict[int, Decimal], meses: list[int]) -> Decimal:
    if not meses:
        return ZERO
    return sum((por_mes.get(m, ZERO) for m in meses), ZERO) / len(meses)


def _base_corrente(hoje: date) -> list[int]:
    return list(range(1, hoje.month)) or [hoje.month]


def meses_vividos(ano: int, hoje: date) -> int:
    if ano < hoje.year:
        return 12
    return hoje.month if ano == hoje.year else 0


def projetar(ano: int, hoje: date, do_ano: dict[int, Decimal], do_anterior: dict[int, Decimal]) -> tuple[Decimal, Decimal]:
    """(média mensal usada para os meses que faltam, total previsto no ano)."""
    if ano < hoje.year:
        total = sum(do_ano.values(), ZERO)
        return total / 12, total
    if ano == hoje.year:
        media = _media(do_ano, _base_corrente(hoje))
        ate_agora = sum((v for m, v in do_ano.items() if m <= hoje.month), ZERO)
        return media, ate_agora + media * (12 - hoje.month)
    if ano - 1 == hoje.year:
        media = _media(do_anterior, _base_corrente(hoje))
    elif ano - 1 < hoje.year:
        media = sum(do_anterior.values(), ZERO) / 12
    else:
        media = ZERO
    return media, media * 12
