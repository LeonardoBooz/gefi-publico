"""Os bancos de que o sistema sabe ler extrato.

Banco novo é um módulo com `ler(bytes) -> ExtratoLido` e uma linha aqui.
O banco vem escolhido pela pessoa, e não adivinhado pelo arquivo: o OFX
da Ailos nem traz o código do banco, e adivinhar errado leria um formato
com as regras de outro sem ninguém perceber.
"""

from collections.abc import Callable
from typing import Literal

from src.integracoes.importadores import ailos, nubank
from src.integracoes.importadores.extrato import ExtratoLido

Banco = Literal["ailos", "nubank"]

LEITORES: dict[str, Callable[[bytes], ExtratoLido]] = {
    "ailos": ailos.ler,
    "nubank": nubank.ler,
}
