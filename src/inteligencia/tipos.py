"""Os tipos que a API e os provedores trocam."""

from dataclasses import dataclass, field
from datetime import date
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from src.orm.models import Conta, Membros

TipoInsight = Literal["alerta", "sugestao", "observacao"]


@dataclass(frozen=True)
class Acao:
    """O próximo passo que um insight ou resposta sugere: um link do app."""

    rotulo: str
    link: str


@dataclass(frozen=True)
class Insight:
    # Estável e com o período dentro: é por ela que se dispensa, e o mesmo
    # aviso pode voltar no mês seguinte se ainda valer.
    chave: str
    tipo: TipoInsight
    titulo: str
    texto: str
    provedor: str
    conta_id: UUID | None = None
    conta_nome: str | None = None
    acao: Acao | None = None
    # Para ordenar: maior aparece primeiro.
    peso: int = 0


@dataclass(frozen=True)
class Resposta:
    texto: str
    provedor: str
    acoes: list[Acao] = field(default_factory=list)
    sugestoes: list[str] = field(default_factory=list)


@dataclass
class Contexto:
    """O que um provedor pode ver. Montado já autorizado.

    `caixas` são os vínculos da pessoa (conta + papel). Com `foco`, só o
    caixa em foco entra: a conversa aberta de dentro de um caixa fala dele.
    """

    session: Session
    usuario_id: UUID
    vinculos: list[tuple[Conta, Membros]]
    hoje: date
    foco: UUID | None = None
    # A conversa até aqui, (autor, texto), autor "user" ou "assistant".
    # Só a IA usa: as regras respondem cada pergunta sozinha.
    historico: list[tuple[str, str]] = field(default_factory=list)

    @property
    def contas(self) -> list[Conta]:
        return [conta for conta, _ in self.vinculos]
