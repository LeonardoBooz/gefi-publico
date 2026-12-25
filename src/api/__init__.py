"""API para empresas: integrações por chave, versionada (/v1).

Separada da API do app de propósito. A do app fala com o navegador, por
cookie de sessão e token CSRF; esta fala com sistemas (ERP, cartão
corporativo), por chave no cabeçalho `Authorization: Bearer gefi_...`.

Uma chave pertence a uma entidade (docs/entidades.md) e só enxerga os
caixas dela. Nada pessoal, nunca.
"""
