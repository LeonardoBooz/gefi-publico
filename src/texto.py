"""Normalização de texto para busca. Sem dependência do resto do sistema."""

import unicodedata


def dobrar(texto: str) -> str:
    """Minúsculo, sem acento e com espaços simples: "  João  Silva" -> "joao silva".

    É a forma em que se guarda E se procura. Comparar as duas pontas na
    mesma forma é o que faz "joao" achar "João" sem extensão do Postgres
    (unaccent), que o banco de produção teria de instalar à parte.
    """
    sem_acento = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(sem_acento.split())
