"""Varredura de autorização: cada endpoint de conta, com três atores.

Existe por causa de um risco específico do refactor que trocou as funções
soltas (`garantir_membro`, `garantir_proprietario`, ...) pela porta única
`garantir(Permissao, ...)`: os testes de funcionalidade pegam um endpoint
que PARA de autorizar, mas não pegam um que passa a autorizar DE MENOS.
Trocar `GERIR_MEMBROS` por `VER_CONTA` numa linha abriria a conta para
qualquer membro e nada acusaria.

Daí a tabela abaixo. Cada endpoint declara qual permissão exige, e o teste
confere as bordas com quatro atores (ver a matriz em
docs/redesenho-caixas.md): quem não é membro leva 404; o membro comum leva
403 no que é da tesouraria ou da administração; o tesoureiro, só no que é
da administração.
"""

import base64
import re
from datetime import date
from types import SimpleNamespace

import pytest

from src.service.autorizacao import Permissao
from tests.extratos_ailos import OFX

# Extrato válido: com arquivo inválido o 409 viria antes do 403 e a
# varredura não mediria a política de lançamento.
EXTRATO = {
    "banco": "ailos",
    "nome_arquivo": "extrato.ofx",
    "conteudo": base64.b64encode(OFX.encode()).decode(),
}

FUTURO = "2027-01-01T00:00:00Z"
OPCOES = [{"titulo": "A"}, {"titulo": "B"}]
REGRA = {
    "descricao": "Unanimidade",
    "quem_vota": "todos",
    "metodo_apuracao": "borda",
    "tipo": "unanimidade",
}


@pytest.fixture(autouse=True)
def predefinidas(session):
    """As predefinições nascem no startup, que o TestClient não dispara."""
    from src.service.regras import semear_predefinidas

    semear_predefinidas(session)


@pytest.fixture
def cenario(client, autenticado, novo_usuario, navegador_de, por_dentro):
    """Uma conta do dono, com um recurso de cada tipo, e três atores.

    - `client`    : o dono (administrador)
    - `tesoureiro`: movimenta o dinheiro, sem administrar
    - `membro`    : só participa
    - `estranho`  : não participa de nada

    O caixa fica com a política padrão, "só a tesouraria lança". O caso
    "todos lançam" é assunto de test_creditar.py.
    """
    conta = client.post("/contas/", json={"nome": "Conta Casa"}).json()

    comum = novo_usuario("comum@gefi.dev", nome="Comum")
    por_dentro(conta["id"], comum.id)
    tesoureiro = novo_usuario("tesoureiro@gefi.dev", nome="Tesoureiro")
    por_dentro(conta["id"], tesoureiro.id, papel="tesoureiro")
    vinculos = client.get(f"/contas/{conta['id']}/membros").json()
    membro_id = next(m["id"] for m in vinculos if m["membro"] == str(comum.id))
    # O vínculo do DONO. A varredura precisa dele na linha de remover
    # membro: o membro comum pode remover a si próprio (sair da conta é
    # direito de qualquer um), então apontar para o vínculo dele mediria a
    # saída, e não a administração que a linha existe para conferir.
    dono_id = next(m["id"] for m in vinculos if m["papel"] == "administrador")

    novo_usuario("estranho@gefi.dev", nome="Estranho")

    transacao = client.post(
        "/transacoes/",
        json={
            "descricao": "Aporte",
            "conta_id": conta["id"],
            "data_efetivacao": "2026-09-01T10:00:00Z",
            "valor": "1000.00",
            "credito": True,
        },
    ).json()
    projeto = client.post(
        f"/contas/{conta['id']}/projetos", json={"nome": "Cadeira"}
    ).json()
    decisao = client.post(
        f"/contas/{conta['id']}/decisoes",
        json={"titulo": "O que compramos?", "data_limite": FUTURO, "opcoes": OPCOES},
    ).json()
    regra = client.post(f"/contas/{conta['id']}/regras", json=REGRA).json()
    categoria = client.post(
        f"/contas/{conta['id']}/categorias", json={"nome": "Mercado"}
    ).json()

    # Contribuição ligada, começando neste mês: a cobrança do membro comum
    # serve à linha de pagar, e a declaração dele, às de conferir.
    client.put(
        f"/contas/{conta['id']}",
        json={"contribuicao_valor": "100.00", "contribuicao_dia": 28,
              "contribuicao_inicio": date.today().isoformat()},
    )
    membro = navegador_de(comum.email)
    (cobranca,) = membro.get(f"/contas/{conta['id']}/contribuicoes/minhas").json()
    pagamento = membro.post(
        f"/contas/{conta['id']}/contribuicoes/{cobranca['id']}/pagamentos",
        json={"valor": "100.00"},
    ).json()

    deposito = client.post(
        f"/contas/{conta['id']}/depositos",
        json={"nome": "Poupanca", "tipo": "poupanca", "valor_inicial": "100.00"},
    ).json()
    # Um segundo movimento: o alvo da linha de desfazer.
    movimento = client.post(
        f"/depositos/{deposito['id']}/movimentos", json={"tipo": "aporte", "valor": "10.00"}
    ).json()["movimentos"][0]

    return SimpleNamespace(
        conta=conta,
        deposito=deposito,
        movimento=movimento,
        membro_id=membro_id,
        dono_id=dono_id,
        transacao=transacao,
        projeto=projeto,
        decisao=decisao,
        regra=regra,
        categoria=categoria,
        cobranca=cobranca,
        pagamento=pagamento,
        membro=membro,
        tesoureiro=navegador_de(tesoureiro.email),
        estranho=navegador_de("estranho@gefi.dev"),
    )


def rotas(c) -> list[tuple[str, str, str, dict | None, Permissao]]:
    """(rótulo, método, caminho, corpo, permissão exigida)."""
    conta = c.conta["id"]
    decisao, projeto = c.decisao["id"], c.projeto["id"]
    regra, transacao = c.regra["id"], c.transacao["id"]
    categoria = c.categoria["id"]
    opcao = c.decisao["opcoes"][0]["id"]
    cobranca, pagamento = c.cobranca["id"], c.pagamento["id"]
    deposito, movimento = c.deposito["id"], c.movimento["id"]

    return [
        # --- VER_CONTA: basta ser membro --------------------------------
        ("buscar conta", "GET", f"/contas/{conta}", None, Permissao.VER_CONTA),
        ("listar membros", "GET", f"/contas/{conta}/membros", None,
         Permissao.VER_CONTA),
        ("listar regras", "GET", f"/contas/{conta}/regras", None,
         Permissao.VER_CONTA),
        ("listar categorias", "GET", f"/contas/{conta}/categorias", None,
         Permissao.VER_CONTA),
        # Criar é de qualquer membro de propósito: classificar
        # lançamento é trabalho do dia a dia, e travar no proprietário
        # faria a pessoa deixar o lançamento sem categoria.
        ("criar categoria", "POST", f"/contas/{conta}/categorias",
         {"nome": "Outra categoria"}, Permissao.VER_CONTA),
        ("buscar regra", "GET", f"/regras/{regra}", None, Permissao.VER_CONTA),
        ("listar projetos", "GET", f"/contas/{conta}/projetos", None,
         Permissao.VER_CONTA),
        ("criar projeto", "POST", f"/contas/{conta}/projetos",
         {"nome": "Outro"}, Permissao.VER_CONTA),
        ("buscar projeto", "GET", f"/projetos/{projeto}", None,
         Permissao.VER_CONTA),
        ("listar reservas", "GET", f"/projetos/{projeto}/reservas", None,
         Permissao.VER_CONTA),
        ("listar anexos do projeto", "GET", f"/projetos/{projeto}/anexos", None,
         Permissao.VER_CONTA),
        ("destinatarios no projeto", "GET", f"/projetos/{projeto}/anexos/destinatarios", None, Permissao.VER_CONTA),
        ("anexar no projeto", "POST", f"/projetos/{projeto}/anexos",
         {"tipo": "link", "url": "https://a.com"}, Permissao.VER_CONTA),

        ("listar decisoes", "GET", f"/contas/{conta}/decisoes", None,
         Permissao.VER_CONTA),
        ("propor decisao", "POST", f"/contas/{conta}/decisoes",
         {"titulo": "Outra", "data_limite": FUTURO, "opcoes": OPCOES},
         Permissao.VER_CONTA),
        ("buscar decisao", "GET", f"/decisoes/{decisao}", None,
         Permissao.VER_CONTA),
        ("votar", "POST", f"/decisoes/{decisao}/votos",
         {"preferencias": [opcao]}, Permissao.VER_CONTA),
        ("listar votos", "GET", f"/decisoes/{decisao}/votos", None,
         Permissao.VER_CONTA),
        # Antes de "apurar": decisão encerrada não recebe anexo.
        ("listar anexos da decisao", "GET", f"/decisoes/{decisao}/anexos", None,
         Permissao.VER_CONTA),
        ("destinatarios na decisao", "GET", f"/decisoes/{decisao}/anexos/destinatarios", None, Permissao.VER_CONTA),
        ("anexar na decisao", "POST", f"/decisoes/{decisao}/anexos",
         {"tipo": "link", "url": "https://a.com"}, Permissao.VER_CONTA),
        ("apurar", "POST", f"/decisoes/{decisao}/apurar", None,
         Permissao.VER_CONTA),
        ("listar transacoes", "GET", f"/transacoes/?conta_id={conta}", None,
         Permissao.VER_CONTA),
        ("resumo de transacoes", "GET", f"/transacoes/resumo?conta_id={conta}",
         None, Permissao.VER_CONTA),
        ("listar importacoes", "GET", f"/contas/{conta}/importacoes", None,
         Permissao.VER_CONTA),
        # Prévia não grava nada: olhar o que entraria é de qualquer membro.
        ("previa de importacao", "POST", f"/contas/{conta}/importacoes/previa",
         EXTRATO, Permissao.VER_CONTA),
        ("buscar transacao", "GET", f"/transacoes/{transacao}", None,
         Permissao.VER_CONTA),
        # Comprovante é de qualquer membro, como o anexo do projeto: quem
        # pagou anexa o recibo mesmo sem poder lançar.
        ("listar anexos da transacao", "GET", f"/transacoes/{transacao}/anexos", None,
         Permissao.VER_CONTA),
        ("destinatarios na transacao", "GET", f"/transacoes/{transacao}/anexos/destinatarios", None, Permissao.VER_CONTA),
        ("anexar na transacao", "POST", f"/transacoes/{transacao}/anexos",
         {"tipo": "link", "url": "https://a.com"}, Permissao.VER_CONTA),
        # Conversa é de quem vê o item: qualquer membro comenta e reage.
        *[
            linha
            for itens, ident in (("transacoes", transacao), ("decisoes", decisao), ("projetos", projeto))
            for linha in (
                (f"comentarios em {itens}", "GET", f"/{itens}/{ident}/comentarios", None, Permissao.VER_CONTA),
                (f"comentar em {itens}", "POST", f"/{itens}/{ident}/comentarios", {"texto": "oi"}, Permissao.VER_CONTA),
                (f"reagir em {itens}", "POST", f"/{itens}/{ident}/reacoes", {"emoji": "👍"}, Permissao.VER_CONTA),
            )
        ],
        # O quadro do mês é do grupo, como os lançamentos.
        ("quadro de contribuicoes", "GET", f"/contas/{conta}/contribuicoes",
         None, Permissao.VER_CONTA),
        ("minhas contribuicoes", "GET",
         f"/contas/{conta}/contribuicoes/minhas", None, Permissao.VER_CONTA),
        # Aponta a cobrança do MEMBRO COMUM: ele declara a dele, e a
        # tesouraria registra pelos outros. Quem mais tentar leva 403 no
        # serviço, e isso é assunto de test_contribuicoes.py.
        ("pagar contribuicao", "POST",
         f"/contas/{conta}/contribuicoes/{cobranca}/pagamentos",
         {"valor": "10.00"}, Permissao.VER_CONTA),
        # O pagamento do cenário é do MEMBRO COMUM: ele e a tesouraria
        # alcançam; outro membro levaria 403 no serviço (test_contribuicoes.py).
        ("comprovantes do pagamento", "GET",
         f"/contas/{conta}/pagamentos/{pagamento}/anexos", None, Permissao.VER_CONTA),
        ("destinatarios comprovante", "GET", f"/contas/{conta}/pagamentos/{pagamento}/anexos/destinatarios", None, Permissao.VER_CONTA),
        ("anexar comprovante", "POST", f"/contas/{conta}/pagamentos/{pagamento}/anexos",
         {"tipo": "link", "url": "https://a.com"}, Permissao.VER_CONTA),
        ("origens da contribuicao", "GET",
         f"/contas/{conta}/contribuicoes/{cobranca}/origens", None,
         Permissao.VER_CONTA),
        ("ver deposito", "GET", f"/depositos/{deposito}", None, Permissao.VER_CONTA),
        # O plano do ano é visto por todo o grupo; definir é da tesouraria.
        ("ver plano do ano", "GET", f"/contas/{conta}/plano?ano=2026", None, Permissao.VER_CONTA),
        ("definir plano", "PUT", f"/contas/{conta}/plano/{categoria}?ano=2026", {"valor": "100.00"},
         Permissao.MOVIMENTAR),
        ("remover plano", "DELETE", f"/contas/{conta}/plano/{categoria}?ano=2026", None,
         Permissao.MOVIMENTAR),
        # --- LANCAR: passa pela política do caixa (aqui, tesouraria) ----
        ("criar transacao", "POST", "/transacoes/",
         {"descricao": "Nova", "conta_id": conta,
          "data_efetivacao": "2026-09-01T10:00:00Z", "valor": "10.00",
          "credito": True},
         Permissao.LANCAR),
        # Editar e apagar é lançar de novo. Antes bastava ser membro, e
        # qualquer um mexia no lançamento dos outros mesmo com a conta
        # restrita.
        ("atualizar transacao", "PUT", f"/transacoes/{transacao}",
         {"descricao": "Outra"}, Permissao.LANCAR),
        # Categorizar é editar o lançamento: mesma regra.
        ("lancamentos para categorizar", "GET", f"/contas/{conta}/categorizar", None,
         Permissao.LANCAR),
        ("categorizar lancamento", "POST", f"/contas/{conta}/categorizar/{transacao}",
         {"categoria_id": categoria}, Permissao.LANCAR),
        ("importar extrato", "POST", f"/contas/{conta}/importacoes", EXTRATO,
         Permissao.LANCAR),
        # Por último entre as de lançamento: as linhas que valem para a
        # tesouraria rodam de fato na varredura, e apagar antes faria a
        # edição acima responder 404 em vez de medir a permissão.
        ("remover transacao", "DELETE", f"/transacoes/{transacao}", None,
         Permissao.LANCAR),
        # --- MOVIMENTAR: só a tesouraria, qualquer que seja a política --
        ("atualizar projeto", "PUT", f"/projetos/{projeto}",
         {"nome": "Renomeado"}, Permissao.MOVIMENTAR),
        # Antes de concluir: com o projeto fechado daria 409, não 201.
        ("reservar no projeto", "POST", f"/projetos/{projeto}/reservas",
         {"valor": "10.00"}, Permissao.MOVIMENTAR),
        ("concluir projeto", "POST", f"/projetos/{projeto}/concluir",
         {"valor_efetivo": "50.00"}, Permissao.MOVIMENTAR),
        ("cancelar projeto", "POST", f"/projetos/{projeto}/cancelar", None,
         Permissao.MOVIMENTAR),
        ("fila de pagamentos", "GET", f"/contas/{conta}/pagamentos", None,
         Permissao.MOVIMENTAR),
        ("criar deposito", "POST", f"/contas/{conta}/depositos",
         {"nome": "Fundo", "tipo": "fundo", "valor_inicial": "10.00"}, Permissao.MOVIMENTAR),
        ("lancamentos livres para deposito", "GET",
         f"/contas/{conta}/depositos/lancamentos-livres?credito=false", None,
         Permissao.MOVIMENTAR),
        ("movimentar deposito", "POST", f"/depositos/{deposito}/movimentos",
         {"tipo": "atualizacao", "valor": "120.00"}, Permissao.MOVIMENTAR),
        # Depois de "movimentar", este já não é o último: a tesouraria leva
        # 409, que não é 403 nem 404, e a borda continua medida.
        ("desfazer movimento", "DELETE", f"/depositos/{deposito}/movimentos/{movimento}",
         None, Permissao.MOVIMENTAR),
        # Com saldo, encerrar dá 409 pelo mesmo motivo.
        ("encerrar deposito", "POST", f"/depositos/{deposito}/encerrar", None,
         Permissao.MOVIMENTAR),
        ("atualizar deposito", "PUT", f"/depositos/{deposito}",
         {"instituicao": "Cooperativa"}, Permissao.MOVIMENTAR),
        # Sem texto de reconhecimento definido: 409 para a tesouraria.
        ("reconhecer no extrato", "POST", f"/depositos/{deposito}/reconhecer", None,
         Permissao.MOVIMENTAR),
        ("excluir deposito", "DELETE", f"/depositos/{deposito}", None,
         Permissao.MOVIMENTAR),
        # Depois da confirmação, contestar dá 409 (já conferido): não é
        # 403 nem 404, então a borda continua medida.
        ("confirmar pagamento", "POST",
         f"/contas/{conta}/pagamentos/{pagamento}/confirmar", {},
         Permissao.MOVIMENTAR),
        ("contestar pagamento", "POST",
         f"/contas/{conta}/pagamentos/{pagamento}/contestar",
         {"motivo": "Não caiu"}, Permissao.MOVIMENTAR),
        # --- GERIR_CONTA: só administrador -----------------------------
        ("atualizar conta", "PUT", f"/contas/{conta}", {"nome": "Nova"},
         Permissao.GERIR_CONTA),
        ("remover conta", "DELETE", f"/contas/{conta}", None,
         Permissao.GERIR_CONTA),
        # --- GERIR_MEMBROS: só administrador ----------------------------
        ("atualizar papeis", "PUT", f"/contas/{conta}/membros/{c.membro_id}",
         {"papel": "tesoureiro"}, Permissao.GERIR_MEMBROS),
        # Aponta o vínculo do DONO: é remover OUTRA pessoa que exige o
        # papel. Seguro na varredura — o estranho para no 404 e o membro
        # comum no 403, então ninguém chega a remover de fato.
        ("remover membro", "DELETE", f"/contas/{conta}/membros/{c.dono_id}",
         None, Permissao.GERIR_MEMBROS),
        # Os três param na porta antes de o id do convite importar, então
        # um id inventado basta para medir 404/403.
        ("listar convites", "GET", f"/contas/{conta}/convites", None,
         Permissao.GERIR_MEMBROS),
        ("convidar", "POST", f"/contas/{conta}/convites",
         {"convidado": "00000000-0000-0000-0000-000000000000"},
         Permissao.GERIR_MEMBROS),
        ("cancelar convite", "DELETE",
         f"/contas/{conta}/convites/00000000-0000-0000-0000-000000000000",
         None, Permissao.GERIR_MEMBROS),
        # --- GERIR_REGRAS: só administrador -----------------------------
        ("criar regra", "POST", f"/contas/{conta}/regras", REGRA,
         Permissao.GERIR_REGRAS),
        ("atualizar regra", "PUT", f"/regras/{regra}",
         {"descricao": "Outra"}, Permissao.GERIR_REGRAS),
        ("remover regra", "DELETE", f"/regras/{regra}", None,
         Permissao.GERIR_REGRAS),
        # --- GERIR_CATEGORIAS: renomear e remover mexem no histórico -
        ("atualizar categoria", "PUT", f"/categorias/{categoria}",
         {"nome": "Renomeada"}, Permissao.GERIR_CATEGORIAS),
        ("remover categoria", "DELETE", f"/categorias/{categoria}", None,
         Permissao.GERIR_CATEGORIAS),
    ]


SO_ADMINISTRADOR = {
    Permissao.GERIR_CONTA,
    Permissao.GERIR_MEMBROS,
    Permissao.GERIR_REGRAS,
    Permissao.GERIR_CATEGORIAS,
}

# Com a política padrão ("só a tesouraria lança"), lançar fica junto de
# movimentar: o membro comum leva 403 nos dois.
DA_TESOURARIA = {Permissao.LANCAR, Permissao.MOVIMENTAR}

# Endpoints com uma SEGUNDA barreira, depois da porta de autorização.
#
# Votar passa por `garantir(VER_CONTA)` no router, e depois por mais uma
# checagem em `ServiceDecisoes`: o direito a voto vem do `quem_vota` da
# regra da decisão, não do vínculo com a conta. Por isso um membro comum
# pode legitimamente levar 403 aqui — o 404 do estranho, esse sim, continua
# sendo responsabilidade da porta e é conferido normalmente.
#
# Propor cai no mesmo caso, e pelo mesmo motivo: abrir uma votação é ato de
# governança, então quem não tem direito a voto na conta também não abre a
# pauta. A regra vive em `ServiceDecisoes` porque depende do `quem_vota` da
# regra da conta, que a porta de autorização não conhece.
#
# São as únicas regras de acesso fora de `autorizacao.py`. Unificá-las
# exigiria a decisão na assinatura, e não a conta.
#
# As origens de uma contribuição são saídas da conta PESSOAL de quem deve:
# só essa pessoa as consulta, nem a tesouraria (test_contribuicoes.py).
SEGUNDA_BARREIRA = {"votar", "propor decisao", "origens da contribuicao"}


def chamar(cliente, metodo, caminho, corpo):
    return cliente.request(metodo, caminho, json=corpo)


def _forma(caminho: str) -> str:
    """Troca ids concretos por `{id}`, para comparar caminho com rota."""
    sem_query = caminho.split("?")[0]
    sem_uuid = re.sub(r"/[0-9a-f]{8}-[0-9a-f-]{27}", "/{id}", sem_query)
    return re.sub(r"\{[a-z_]+\}", "{id}", sem_uuid)


def test_a_tabela_cobre_todos_os_endpoints_de_conta(cenario):
    """Guarda-costas da própria tabela.

    Endpoint novo sem linha aqui passaria despercebido e a varredura
    deixaria de valer. A lista de rotas sai do OpenAPI, e não de
    `app.routes`: nesta versão do FastAPI os routers incluídos ficam
    aninhados em `_IncludedRouter`, então `app.routes` não os enxerga — e
    este teste passaria sem comparar nada.
    """
    from src.main import app

    caminhos = app.openapi()["paths"]
    das_rotas = {
        (metodo.upper(), _forma(caminho))
        for caminho, operacoes in caminhos.items()
        for metodo in operacoes
        # As rotas de empresa (/entidades/...) que citam um caixa são
        # guardadas pela administração da EMPRESA, não pelo papel no caixa:
        # cobertas em test_entidades.py (test_quem_nao_administra_a_empresa_nao_mexe).
        if not caminho.startswith("/entidades/") and (
            "{conta_id}" in caminho
            or caminho.startswith(("/projetos", "/decisoes", "/transacoes", "/depositos/{"))
            or caminho.startswith(("/regras/{", "/categorias/{"))
        )
    }
    da_tabela = {
        (metodo, _forma(caminho)) for _, metodo, caminho, _, _ in rotas(cenario)
    }

    assert das_rotas, "nenhuma rota de conta encontrada — o filtro quebrou"
    assert not das_rotas - da_tabela, (
        f"endpoints sem cobertura de autorizacao: {das_rotas - da_tabela}"
    )


def test_estranho_nao_alcanca_nada(cenario):
    """Quem não é membro leva 404 em tudo — nem descobre que a conta existe."""
    falhas = [
        f"{rotulo}: {resposta.status_code} (esperado 404)"
        for rotulo, metodo, caminho, corpo, _ in rotas(cenario)
        if (resposta := chamar(cenario.estranho, metodo, caminho, corpo))
        .status_code != 404
    ]

    assert not falhas, "\n".join(falhas)


def _barrados(cliente, cenario, permissoes) -> list[str]:
    """Rotas destas permissões em que o cliente NÃO levou 403."""
    falhas = []
    for rotulo, metodo, caminho, corpo, permissao in rotas(cenario):
        if permissao not in permissoes:
            continue
        resposta = chamar(cliente, metodo, caminho, corpo)
        if resposta.status_code != 403:
            falhas.append(f"{rotulo}: {resposta.status_code} (esperado 403)")
    return falhas


def _alcancados(cliente, cenario, permissoes) -> list[str]:
    """Rotas destas permissões em que o cliente foi barrado sem dever."""
    falhas = []
    for rotulo, metodo, caminho, corpo, permissao in rotas(cenario):
        if permissao not in permissoes or rotulo in SEGUNDA_BARREIRA:
            continue
        resposta = chamar(cliente, metodo, caminho, corpo)
        if resposta.status_code in (403, 404):
            falhas.append(f"{rotulo}: {resposta.status_code} (nao devia barrar)")
    return falhas


def test_membro_comum_nao_faz_o_que_e_da_tesouraria_nem_da_administracao(cenario):
    """O ponto cego do refactor: autorizar de menos não quebra mais nada."""
    falhas = _barrados(cenario.membro, cenario, SO_ADMINISTRADOR | DA_TESOURARIA)
    assert not falhas, "\n".join(falhas)


def test_membro_comum_alcanca_o_que_e_de_membro(cenario):
    """A borda oposta: autorizar demais também é defeito."""
    falhas = _alcancados(cenario.membro, cenario, {Permissao.VER_CONTA})
    assert not falhas, "\n".join(falhas)


def test_tesoureiro_nao_administra(cenario):
    falhas = _barrados(cenario.tesoureiro, cenario, SO_ADMINISTRADOR)
    assert not falhas, "\n".join(falhas)


def test_tesoureiro_movimenta_e_lanca(cenario):
    falhas = _alcancados(
        cenario.tesoureiro, cenario, DA_TESOURARIA | {Permissao.VER_CONTA}
    )
    assert not falhas, "\n".join(falhas)
