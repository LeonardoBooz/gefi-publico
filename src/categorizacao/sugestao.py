"""De que categoria um lançamento provavelmente é. Funções puras.

Duas fontes, nesta ordem:
1. o histórico da própria conta: a mesma descrição (normalizada) já foi
   categorizada antes; vence a categoria mais usada nela;
2. palavras-chave para as predefinidas ("posto" → Combustível).

A segunda só serve quando a conta nunca viu aquela descrição. Sugestão é
sugestão: a pessoa confirma com um toque, ou escolhe outra.
"""

import re
import unicodedata
from collections import Counter

# Prefixos de banco que não dizem nada sobre o gasto.
_PREFIXOS = re.compile(
    r"^(?:(?:debito|credito|cartao|compra|pagamento|pagto|pg|pix|ted|doc|transf\w*|"
    r"enviado|recebido|deb|cred|automatico|no|em|de)\b[\s.-]*|[\s.-]+)+",
)

# (palavras, nome da predefinida). A primeira que bater vence.
PALAVRAS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("ifood", "rappi", "ze delivery", "aiqfome", "delivery"), "Delivery"),
    (("uber", "99app", "99 pop", "99pop", "cabify", "indriver"), "App de transporte"),
    (("posto", "combustivel", "gasolina", "shell", "ipiranga", "petrobras", "br mania"), "Combustível"),
    (("estacionamento", "estapar", "pedagio", "sem parar", "conectcar", "veloe"), "Estacionamento e pedágio"),
    (("supermercado", "mercado", "atacadao", "assai", "carrefour", "hortifruti", "angeloni", "giassi", "fort atacadista", "big "), "Mercado"),
    (("padaria", "panificadora", "cafe", "cafeteria", "starbucks", "confeitaria"), "Café e padaria"),
    (("restaurante", "lanchonete", "pizzaria", "hamburgueria", "churrascaria", "burger", "mc donalds", "mcdonalds", "outback", "sushi"), "Restaurante"),
    (("farmacia", "drogaria", "droga raia", "drogasil", "panvel", "pague menos"), "Farmácia"),
    (("academia", "smart fit", "smartfit", "bluefit", "gympass", "wellhub", "crossfit"), "Academia"),
    (("pet", "petz", "cobasi", "veterinari", "racao"), "Pets"),
    (("netflix", "spotify", "disney", "hbo", "max.com", "prime video", "globoplay", "youtube premium", "deezer", "crunchyroll", "paramount", "apple.com"), "Streaming"),
    (("vivo", "claro", "tim ", "telefonica", "oi ", "internet", "net servicos", "fibra"), "Internet e telefone"),
    (("celesc", "copel", "cemig", "enel", "light", "energia", "sabesp", "casan", "samae", "agua", "saneamento", "comgas", "gas "), "Contas da casa"),
    (("aluguel", "imobiliaria", "condominio"), "Aluguel"),
    (("latam", "gol linhas", "azul linhas", "booking", "airbnb", "hotel", "pousada", "decolar", "passagem"), "Viagem"),
    (("renner", "riachuelo", "c&a", "cea ", "zara", "shein", "hering", "centauro", "netshoes"), "Roupas"),
    (("amazon", "mercadolivre", "mercado livre", "magazine", "magalu", "americanas", "shopee", "aliexpress", "kabum"), "Compras"),
    (("hospital", "clinica", "laboratorio", "medic", "dentista", "odonto", "unimed", "plano de saude"), "Saúde"),
    (("escola", "faculdade", "universidade", "curso", "udemy", "alura", "livraria"), "Educação"),
    (("cinema", "ingresso", "show", "teatro", "steam", "playstation", "xbox", "nintendo"), "Lazer"),
    (("iof", "imposto", "ipva", "iptu", "tarifa", "anuidade", "juros", "multa", "darf", "das "), "Impostos e taxas"),
    (("salario", "folha", "pagamento de salario", "vencimento"), "Salário"),
    (("rendimento", "rend pago", "juros sobre", "dividendo", "cr.apl", "resgate"), "Rendimentos"),
    (("estorno", "reembolso", "devolucao", "cashback"), "Reembolso"),
)


def normalizar(descricao: str) -> str:
    """Minúsculas, sem acento, sem números nem prefixos de banco."""
    texto = unicodedata.normalize("NFKD", descricao.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"\d+", " ", texto)
    texto = re.sub(r"[^a-z&. ]+", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return _PREFIXOS.sub("", texto).strip() or texto


def por_palavra(descricao: str) -> str | None:
    """O nome da predefinida que a descrição sugere, se alguma."""
    texto = f" {normalizar(descricao)} "
    for palavras, nome in PALAVRAS:
        if any(p in texto for p in palavras):
            return nome
    return None


def mais_usada(contagem: Counter) -> object | None:
    return contagem.most_common(1)[0][0] if contagem else None
