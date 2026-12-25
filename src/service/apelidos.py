"""O identificador público de uma pessoa.

Existe para que alguém possa ser encontrado sem que o e-mail dela precise
circular. O e-mail é dado de contato — identifica a pessoa fora daqui, serve
para redefinir senha e para receber mensagem, e não deve ser o que se digita
para adicionar alguém a uma conta. O apelido não leva a lugar nenhum fora do
GEFI: saber que existe `@ana.souza` não dá acesso a nada.

É por isso que ele é obrigatório e único. Um identificador público opcional
não resolve nada, porque a interface continuaria tendo de cair no e-mail
para a metade das pessoas.
"""

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.orm.models import Usuario as UsuarioORM

# Minúsculas, dígito, ponto e sublinhado. Sem maiúscula para que não existam
# dois apelidos que se leem igual — `@Ana` e `@ana` seriam a mesma pessoa aos
# olhos de quem digita, e duas linhas diferentes no banco.
PADRAO_APELIDO = r"^[a-z0-9](?:[a-z0-9._]{1,18}[a-z0-9])$"

TAMANHO_MINIMO = 3
TAMANHO_MAXIMO = 20

_INVALIDOS = re.compile(r"[^a-z0-9._]+")
_REPETIDOS = re.compile(r"[._]{2,}")


def normalizar(bruto: str) -> str:
    """Põe o que foi digitado na forma canônica, sem validar.

    Serve tanto para a entrada quanto para a busca: quem procura `@Ana.Souza`
    tem de achar `ana.souza`, senão o identificador público não cumpre a
    função de ser digitável de memória.
    """
    # NFKD separa o acento da letra, e o filtro abaixo descarta o acento.
    sem_acento = unicodedata.normalize("NFKD", bruto.strip().lower())
    sem_acento = sem_acento.encode("ascii", "ignore").decode("ascii")
    limpo = _INVALIDOS.sub("", sem_acento.lstrip("@"))
    limpo = _REPETIDOS.sub(".", limpo).strip("._")
    return limpo[:TAMANHO_MAXIMO]


def _disponivel(session: Session, apelido: str) -> bool:
    return (
        session.scalars(
            select(UsuarioORM.id).where(UsuarioORM.apelido == apelido)
        ).first()
        is None
    )


def sugerir(session: Session, email: str, nome: str = "") -> str:
    """Um apelido livre, para quem se cadastrou sem escolher um.

    Sai da parte local do e-mail — é o que a pessoa reconhece como sendo
    dela. O e-mail em si não é exposto por isso: `maria.silva@provedor.com`
    vira `@maria.silva`, que não diz em que provedor a conta está nem
    permite escrever para ela.
    """
    base = normalizar(email.split("@")[0]) or normalizar(nome) or "pessoa"
    # Um `a` repetido é preferível a truncar, porque o apelido precisa
    # caber no mínimo sem virar outro nome.
    base = base.ljust(TAMANHO_MINIMO, "0")[:TAMANHO_MAXIMO]

    if _disponivel(session, base):
        return base

    # O sufixo entra encurtando a base, para nunca passar do teto.
    for sufixo in range(2, 1000):
        cauda = str(sufixo)
        candidato = f"{base[: TAMANHO_MAXIMO - len(cauda)]}{cauda}"
        if _disponivel(session, candidato):
            return candidato

    raise RuntimeError(f"Sem apelido livre a partir de {base!r}")
