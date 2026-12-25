"""A inteligência do Gefi: insights e conversa, por trás de provedores.

A interface (painel de conversa e cartões de insight) fala com uma API só,
e a API pergunta a PROVEDORES. Hoje há um, de regras determinísticas
(`regras.py`). Os próximos entram ao lado dele sem mudar a API nem a tela:

- inferência própria (modelos que vamos treinar sobre os lançamentos);
- MCP do Gefi (um servidor nosso, que expõe ferramentas a modelos);
- MCP da pessoa (o servidor que ela mesma conectar).

Regra que vale para todos: um provedor só enxerga o `Contexto` que recebe,
e o contexto só contém caixas em que a pessoa é membro. A autorização é
feita ANTES, por quem monta o contexto, nunca pelo provedor.
"""
