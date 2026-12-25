"""O contrato de um provedor e a lista dos que existem."""

from dataclasses import dataclass
from typing import Literal, Protocol

from src.inteligencia.tipos import Contexto, Insight, Resposta

# ativo: respondendo. disponivel: pronto, falta a pessoa ligar.
Estado = Literal["ativo", "disponivel", "em_breve"]


class Provedor(Protocol):
    nome: str

    def insights(self, contexto: Contexto) -> list[Insight]:
        """Observações e sugestões sobre o que o contexto mostra."""
        ...

    def responder(self, pergunta: str, contexto: Contexto) -> Resposta | None:
        """A resposta, ou None se este provedor não sabe responder isso."""
        ...


@dataclass(frozen=True)
class Descricao:
    """Como um provedor aparece na tela "Inteligência e conexões"."""

    id: str
    nome: str
    descricao: str
    estado: Estado
    # O que ele poderá ver e fazer, dito antes de a pessoa ligar.
    acessos: tuple[str, ...]


CATALOGO = (
    Descricao(
        id="regras",
        nome="Inteligência do Gefi",
        descricao=(
            "Observações calculadas a partir dos seus lançamentos, projetos, "
            "contribuições e decisões. Roda no nosso servidor, sem enviar nada "
            "para fora."
        ),
        estado="ativo",
        acessos=(
            "Lê os lançamentos, projetos, contribuições e decisões dos caixas em que você está",
            "Não lança, não move dinheiro e não vota por você",
        ),
    ),
    Descricao(
        id="ia",
        nome="Respostas por IA",
        descricao=(
            "O Claude, da Anthropic, responde perguntas livres sobre o seu dinheiro "
            "(\"quanto gastei com mercado desde setembro?\", \"dá para comprar o sofá "
            "mês que vem?\") consultando os seus dados no Gefi."
        ),
        estado="em_breve",
        acessos=(
            "Lê, só quando você pergunta, os dados dos caixas em que você está",
            "Sua pergunta, a conversa e os dados consultados são enviados à Anthropic para gerar a resposta",
            "Não lança, não move dinheiro e não vota por você",
            "Desligue quando quiser: as próximas perguntas voltam a ser respondidas só pelas regras",
        ),
    ),
    Descricao(
        id="inferencia",
        nome="Análises avançadas",
        descricao=(
            "Modelos próprios do Gefi para prever gastos do mês e achar padrões nos "
            "seus lançamentos."
        ),
        estado="em_breve",
        acessos=("Os mesmos dados da Inteligência do Gefi, só leitura",),
    ),
    Descricao(
        id="mcp_gefi",
        nome="MCP do Gefi",
        descricao=(
            "Um servidor MCP oficial para você usar o Gefi de dentro do seu "
            "assistente de IA preferido."
        ),
        estado="em_breve",
        acessos=(
            "Só o que você autorizar, caixa por caixa",
            "Acesso revogável a qualquer momento",
        ),
    ),
    Descricao(
        id="mcp_usuario",
        nome="Seu próprio MCP",
        descricao=(
            "Conecte um servidor MCP seu para o Gefi usar ferramentas e dados "
            "que você já tem."
        ),
        estado="em_breve",
        acessos=(
            "O Gefi só chama as ferramentas que você liberar",
            "Nada dos seus caixas sai sem a sua autorização",
        ),
    ),
)


def ativos() -> list[Provedor]:
    # Importado aqui para o catálogo não depender das implementações.
    from src.inteligencia.regras import ProvedorRegras

    return [ProvedorRegras()]
