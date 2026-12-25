"""Respostas por IA: o Claude, da Anthropic, com ferramentas só de leitura.

Aqui está a capacidade que as regras não têm: entender pergunta livre
("quanto gastei com mercado desde setembro?", "dá para comprar o sofá
mês que vem?") e combinar dados para responder. O modelo nunca vê o
banco. Ele pede FERRAMENTAS, e cada uma roda aqui dentro, com o mesmo
`Contexto` autorizado das regras: só os caixas em que a pessoa é membro.
Pedir um caixa de fora devolve erro para o modelo, não dados.

O que vai para a Anthropic: a pergunta, o histórico da conversa e o
resultado das ferramentas que o modelo pedir. Por isso só roda para quem
ligou a opção (`Usuario.ia_consentida_em`) e com a chave configurada.

O laço é o "manual" da Messages API, com teto de voltas: a ferramenta é
barata, mas um laço sem fim é conta sem fim.
"""

import json
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal

import anthropic

from src import config
from src.inteligencia.regras import ProvedorRegras, reais
from src.inteligencia.tipos import Contexto, Resposta
from src.orm.models import TIPO_CONTA_PESSOAL
from src.orm.models import Usuario as UsuarioORM
from src.service.contribuicoes import ServiceContribuicoes
from src.service.painel import ServicePainel
from src.service.fechamento import ServiceFechamento
from src.service.retrospectiva import ServiceRetrospectiva
from src.service.transacoes import ServiceTransacoes
from src.transacao.filtros import FiltroTransacoes

logger = logging.getLogger("gefi.ia")

NOME = "ia"
MAX_VOLTAS = 6
MAX_LANCAMENTOS = 50

SISTEMA = """Você é o Gefi, o assistente de um gestor financeiro pessoal e \
compartilhado. Quem conversa com você é uma pessoa que usa o Gefi; os \
"caixas" são contas compartilhadas (casa, república, viagem, verba de \
equipe) e "Minhas finanças" é a conta pessoal dela.

Como responder:
- Responda em português do Brasil, curto e direto, como numa conversa. \
Sem títulos nem tabelas; listas curtas com "•" quando ajudar.
- Todo número vem das ferramentas. Nunca invente valor, data, nome ou \
lançamento. Se as ferramentas não trazem o dado, diga que não encontrou.
- Valores em reais no formato R$ 1.234,56. Datas como 05/12.
- Você só lê. Não lança, não move dinheiro, não reserva e não vota. Se \
pedirem isso, explique onde a pessoa faz no app (Transações, Projetos, \
Decisões, a página do caixa).
- Pode dar sugestões e opinião sobre as finanças, deixando claro o que é \
sugestão. Não é aconselhamento financeiro profissional.
- O Gefi pensa no ano inteiro, não no mês. Para perguntas sobre o ano, \
o ritmo, o plano ou "vou fechar no azul?", use painel_do_ano: ele traz o \
que já aconteceu, a previsão até dezembro pelo ritmo atual e o plano por \
categoria. Para "como foi meu ano", use retrospectiva_do_ano; para \
"como foi o mês", fechamento_do_mes (e lembre que dá para fechar o mês \
em Painel > Fechar o mês). Ao sugerir \
cortes, lembre que a pessoa pode testar cenários no simulador "e se…" do \
painel e gravar o plano em Planejar.
- Assuntos fora das finanças da pessoa: responda em uma frase que você \
ajuda com o dinheiro dela no Gefi."""

FERRAMENTAS = [
    {
        "name": "listar_caixas",
        "description": (
            "Lista os caixas e a conta pessoal que a pessoa vê: id, nome, tipo, papel dela, "
            "saldo, reservado para projetos e livre. Comece por aqui para saber os ids."
        ),
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "buscar_lancamentos",
        "description": (
            f"Lançamentos (entradas e saídas), do mais recente ao mais antigo, até {MAX_LANCAMENTOS}. "
            "Filtros opcionais: caixa, período (AAAA-MM-DD), tipo e texto na descrição."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "conta_id": {"type": "string", "description": "Id de um caixa de listar_caixas."},
                "desde": {"type": "string", "description": "Data inicial, AAAA-MM-DD."},
                "ate": {"type": "string", "description": "Data final, AAAA-MM-DD."},
                "tipo": {"type": "string", "enum": ["entrada", "saida"]},
                "texto": {"type": "string", "description": "Trecho da descrição."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "gastos_por_categoria",
        "description": "Soma das saídas por categoria num período, somando os caixas ou num só.",
        "input_schema": {
            "type": "object",
            "properties": {
                "desde": {"type": "string", "description": "AAAA-MM-DD"},
                "ate": {"type": "string", "description": "AAAA-MM-DD"},
                "conta_id": {"type": "string"},
            },
            "required": ["desde", "ate"],
            "additionalProperties": False,
        },
    },
    {
        "name": "listar_projetos",
        "description": "Projetos em aberto (objetivos de compra): alvo e quanto já está reservado.",
        "input_schema": {
            "type": "object",
            "properties": {"conta_id": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "minhas_contribuicoes",
        "description": "Contribuições mensais da pessoa nos caixas que cobram: mês, valor, situação, quanto falta.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "decisoes_pendentes",
        "description": "Decisões abertas que esperam o voto da pessoa, com prazo.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "avisos_do_gefi",
        "description": "Os avisos automáticos do Gefi agora: gasto que subiu, atraso, reserva acima do saldo...",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "painel_do_ano",
        "description": (
            "O ano inteiro, mês a mês: entradas, saídas e saldo de cada mês (meses que ainda "
            "não chegaram vêm previstos pela média dos já fechados), totais, previsão até "
            "dezembro e, por categoria, o realizado, a previsão e o plano do ano. Sem conta_id, "
            "soma todas as contas da pessoa."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ano": {"type": "integer", "description": "Ano, AAAA. Padrão: o ano corrente."},
                "conta_id": {"type": "string", "description": "Id de um caixa de listar_caixas."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "retrospectiva_do_ano",
        "description": (
            "O ano em destaques: quanto sobrou e a comparação com o ano anterior, mês mais caro "
            "e mais leve, categorias que mais levaram, o que subiu e caiu, maiores lançamentos, "
            "dias sem gastar, plano cumprido e metas concluídas. Em ano que ainda corre, até hoje."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ano": {"type": "integer", "description": "Ano, AAAA. Padrão: o ano corrente."},
                "conta_id": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "fechamento_do_mes",
        "description": (
            "O fechamento de um mês: entradas, saídas e quanto sobrou contra o mês anterior, "
            "categorias de gasto contra a média dos três meses antes, o que falta resolver "
            "(lançamentos sem categoria, saldo de depósitos, contribuição dos caixas, plano) "
            "e se a pessoa já fechou o mês, com a nota dela."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "mes": {"type": "string", "description": "Mês, AAAA-MM. Padrão: o mês passado."},
                "conta_id": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
]


class ErroDeFerramenta(Exception):
    """Vira um tool_result com is_error: o modelo lê e corrige o pedido."""


def disponivel() -> bool:
    return config.IA_HABILITADA


class Ferramentas:
    """A ponte entre o modelo e os dados. Tudo passa por `_caixa`."""

    def __init__(self, contexto: Contexto) -> None:
        self.ctx = contexto
        self.regras = ProvedorRegras()

    def executar(self, nome: str, entrada: dict) -> str:
        metodo = getattr(self, f"f_{nome}", None)
        if metodo is None:
            raise ErroDeFerramenta(f"Ferramenta desconhecida: {nome}")
        return json.dumps(metodo(**entrada), ensure_ascii=False, default=str)

    def _caixa(self, conta_id: str | None):
        """O caixa pedido, se for da pessoa. Senão, erro, nunca dado."""
        if conta_id is None:
            return None
        for conta, membro in self.ctx.vinculos:
            if str(conta.id) == conta_id:
                return conta, membro
        raise ErroDeFerramenta("Caixa não encontrado entre os da pessoa. Use listar_caixas.")

    def _vinculos(self, conta_id: str | None):
        achado = self._caixa(conta_id)
        return [achado] if achado else self.ctx.vinculos

    @staticmethod
    def _data(texto: str | None) -> date | None:
        if not texto:
            return None
        try:
            return date.fromisoformat(texto)
        except ValueError as exc:
            raise ErroDeFerramenta(f"Data inválida: {texto}. Use AAAA-MM-DD.") from exc

    def f_listar_caixas(self) -> list[dict]:
        saida = []
        for conta, membro in self.ctx.vinculos:
            saldo, reservado = self.regras._saldo_e_reservado(self.ctx, conta.id)
            saida.append({
                "id": str(conta.id),
                "nome": conta.nome,
                "tipo": "pessoal" if conta.tipo == TIPO_CONTA_PESSOAL else "caixa",
                "meu_papel": membro.papel,
                "saldo": reais(saldo),
                "reservado": reais(reservado),
                "livre": reais(saldo - reservado),
                "contribuicao_mensal": reais(conta.contribuicao_valor) if conta.contribuicao_valor else None,
            })
        return saida

    def f_buscar_lancamentos(self, conta_id=None, desde=None, ate=None, tipo=None, texto=None) -> dict:
        servico = ServiceTransacoes(self.ctx.session)
        nomes = {conta.id: conta.nome for conta, _ in self.ctx.vinculos}
        linhas = []
        for conta, _ in self._vinculos(conta_id):
            filtro = FiltroTransacoes(
                conta_id=conta.id,
                visivel_para=self.ctx.usuario_id,
                credito=None if tipo is None else tipo == "entrada",
                desde=self._data(desde),
                ate=self._data(ate),
            )
            linhas += servico.listar(filtro=filtro, limite=500)
        if texto:
            linhas = [t for t in linhas if texto.lower() in t.descricao.lower()]
        linhas.sort(key=lambda t: t.data_efetivacao, reverse=True)
        return {
            "total_encontrado": len(linhas),
            "mostrando": min(len(linhas), MAX_LANCAMENTOS),
            "lancamentos": [
                {
                    "data": t.data_efetivacao.date().isoformat(),
                    "descricao": t.descricao,
                    "valor": reais(t.valor),
                    "tipo": "entrada" if t.credito else "saida",
                    "categoria": t.categoria_nome,
                    "caixa": nomes.get(t.conta_id),
                }
                for t in linhas[:MAX_LANCAMENTOS]
            ],
        }

    def f_gastos_por_categoria(self, desde, ate, conta_id=None) -> dict:
        de, fim = self._data(desde), self._data(ate)
        totais: dict[str, Decimal] = {}
        for conta, _ in self._vinculos(conta_id):
            for nome, valor in self.regras._gastos_por_categoria(self.ctx, conta.id, de, fim).items():
                chave = nome or "Sem categoria"
                totais[chave] = totais.get(chave, Decimal(0)) + valor
        total = sum(totais.values(), Decimal(0))
        return {
            "total": reais(total),
            "categorias": [
                {"categoria": nome, "valor": reais(valor)}
                for nome, valor in sorted(totais.items(), key=lambda kv: -kv[1])
            ],
        }

    def f_listar_projetos(self, conta_id=None) -> list[dict]:
        saida = []
        for conta, _ in self._vinculos(conta_id):
            for projeto, reservado in self.regras._projetos_abertos(self.ctx, conta.id):
                saida.append({
                    "projeto": projeto.nome,
                    "caixa": conta.nome,
                    "alvo": reais(projeto.valor_alvo) if projeto.valor_alvo else None,
                    "reservado": reais(Decimal(reservado)),
                })
        return saida

    def f_minhas_contribuicoes(self) -> list[dict]:
        servico = ServiceContribuicoes(self.ctx.session)
        saida = []
        for conta, _ in self.ctx.vinculos:
            if conta.tipo == TIPO_CONTA_PESSOAL or not conta.contribuicao_valor:
                continue
            for c in servico.minhas(conta.id, self.ctx.usuario_id):
                saida.append({
                    "caixa": conta.nome,
                    "mes": c.competencia.strftime("%m/%Y"),
                    "vencimento": c.vencimento.isoformat(),
                    "devido": reais(c.valor_devido),
                    "falta": reais(c.falta),
                    "situacao": c.situacao,
                })
        return saida

    def f_decisoes_pendentes(self) -> list[dict]:
        saida = []
        for conta, membro in self.ctx.vinculos:
            if conta.tipo == TIPO_CONTA_PESSOAL:
                continue
            for d in self.regras._decisoes_sem_meu_voto(self.ctx, conta, membro):
                saida.append({"decisao": d.titulo, "caixa": conta.nome, "prazo": d.data_limite.date().isoformat()})
        return saida

    def f_avisos_do_gefi(self) -> list[dict]:
        return [
            {"titulo": i.titulo, "texto": i.texto, "caixa": i.conta_nome}
            for i in self.regras.insights(self.ctx)
        ]

    def _ano_e_contas(self, ano, conta_id):
        if ano is not None and not (2000 <= int(ano) <= 2100):
            raise ErroDeFerramenta("Ano fora do intervalo. Use AAAA, entre 2000 e 2100.")
        achado = self._caixa(conta_id)
        contas = [achado[0].id] if achado else [conta.id for conta, _ in self.ctx.vinculos]
        return int(ano or self.ctx.hoje.year), contas

    def f_painel_do_ano(self, ano=None, conta_id=None) -> dict:
        ano, contas = self._ano_e_contas(ano, conta_id)
        if not contas:
            return {"ano": ano, "aviso": "A pessoa ainda não tem contas."}
        p = ServicePainel(self.ctx.session).anual(self.ctx.usuario_id, ano, contas, hoje=self.ctx.hoje)
        t = p.totais

        def categoria(c):
            item = {"categoria": c.nome, "realizado": reais(c.total), "previsto_no_ano": reais(c.projetado),
                    "ano_anterior": reais(c.ano_anterior)}
            if c.planejado is not None:
                item["plano"] = reais(c.planejado)
            return item

        return {
            "ano": ano,
            "mes_atual": p.mes_atual,
            "totais": {
                "entradas_ate_agora": reais(t.entradas),
                "saidas_ate_agora": reais(t.saidas),
                "resultado_ate_agora": reais(t.resultado),
                "entradas_previstas_no_ano": reais(t.entradas_projetadas),
                "saidas_previstas_no_ano": reais(t.saidas_projetadas),
                "saldo_inicial": reais(t.saldo_inicial),
                "saldo_em_dezembro": reais(t.saldo_final),
                "parte_guardada": f"{t.poupanca * 100:.0f}%" if t.poupanca is not None else None,
                "lancamentos_sem_categoria": t.sem_categoria,
            },
            "meses": [
                {"mes": m.mes, "entradas": reais(m.entradas), "saidas": reais(m.saidas),
                 "saldo_fim": reais(m.saldo_final), "previsto": m.previsto}
                for m in p.meses
            ],
            "saidas_por_categoria": [categoria(c) for c in p.saidas_por_categoria],
            "entradas_por_categoria": [categoria(c) for c in p.entradas_por_categoria],
        }

    def f_retrospectiva_do_ano(self, ano=None, conta_id=None) -> dict:
        ano, contas = self._ano_e_contas(ano, conta_id)
        if not contas:
            return {"ano": ano, "aviso": "A pessoa ainda não tem contas."}
        r = ServiceRetrospectiva(self.ctx.session).do_ano(self.ctx.usuario_id, ano, contas, hoje=self.ctx.hoje)
        return r.model_dump(mode="json", exclude={"disponiveis", "contas"})

    def f_fechamento_do_mes(self, mes=None, conta_id=None) -> dict:
        if mes is None:
            inicio = (self.ctx.hoje.replace(day=1) - timedelta(days=1)).replace(day=1)
        else:
            try:
                inicio = datetime.strptime(str(mes), "%Y-%m").date()
            except ValueError:
                raise ErroDeFerramenta("Mês inválido. Use AAAA-MM.") from None
        _, contas = self._ano_e_contas(inicio.year, conta_id)
        if not contas:
            return {"mes": f"{inicio:%Y-%m}", "aviso": "A pessoa ainda não tem contas."}
        usuario = self.ctx.session.get(UsuarioORM, self.ctx.usuario_id)
        f = ServiceFechamento(self.ctx.session).do_mes(usuario, inicio, contas, hoje=self.ctx.hoje)
        return f.model_dump(mode="json", exclude={"contas", "escolhidas", "fechados_no_ano"})


def _cliente() -> anthropic.Anthropic:
    return anthropic.Anthropic()


class ProvedorIA:
    nome = NOME

    def insights(self, contexto: Contexto):
        # Avisos continuam determinísticos (regras): conferíveis e grátis.
        return []

    def responder(self, pergunta: str, contexto: Contexto) -> Resposta | None:
        ferramentas = Ferramentas(contexto)
        hoje = contexto.hoje
        foco = ""
        if contexto.foco is not None and contexto.vinculos:
            foco = f" A conversa foi aberta dentro do caixa \"{contexto.vinculos[0][0].nome}\": fale dele."
        # Dado que muda a cada dia vai numa mensagem de sistema no fim, e não
        # no `system`: o prefixo (sistema + ferramentas) fica igual e cacheável.
        mensagens: list = [
            *({"role": autor, "content": texto} for autor, texto in contexto.historico),
            {"role": "user", "content": pergunta},
            {
                "role": "system",
                "content": f"Hoje é {hoje:%d/%m/%Y}; o mês passado começou em "
                f"{(hoje.replace(day=1) - timedelta(days=1)).replace(day=1):%d/%m/%Y}.{foco}",
            },
        ]
        cliente = _cliente()
        for _ in range(MAX_VOLTAS):
            resposta = cliente.beta.messages.create(
                model=config.IA_MODELO,
                max_tokens=16000,
                system=SISTEMA,
                tools=FERRAMENTAS,
                messages=mensagens,
                output_config={"effort": config.IA_ESFORCO},
                cache_control={"type": "ephemeral"},
                # Se o modelo recusar por cautela, a API tenta outro na hora.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            if resposta.stop_reason == "refusal":
                return Resposta(
                    texto="Não consigo ajudar com isso. Posso falar do seu saldo, gastos, projetos e decisões.",
                    provedor=NOME,
                )
            if resposta.stop_reason == "pause_turn":
                mensagens.append({"role": "assistant", "content": resposta.content})
                continue
            pedidos = [b for b in resposta.content if b.type == "tool_use"]
            if not pedidos:
                texto = "\n".join(b.text for b in resposta.content if b.type == "text").strip()
                return Resposta(texto=texto or "Não encontrei uma resposta.", provedor=NOME)
            # O conteúdo inteiro volta, sem mexer: blocos de pensamento inclusos.
            mensagens.append({"role": "assistant", "content": resposta.content})
            resultados = []
            for pedido in pedidos:
                try:
                    conteudo, erro = ferramentas.executar(pedido.name, dict(pedido.input or {})), False
                except (ErroDeFerramenta, TypeError) as exc:
                    conteudo, erro = f"Erro: {exc}", True
                resultados.append({
                    "type": "tool_result",
                    "tool_use_id": pedido.id,
                    "content": conteudo,
                    "is_error": erro,
                })
            # Todos os resultados numa mensagem só.
            mensagens.append({"role": "user", "content": resultados})
        logger.warning("IA passou de %s voltas sem responder", MAX_VOLTAS)
        return Resposta(
            texto="Essa ficou complicada demais para mim agora. Tente perguntar por partes.",
            provedor=NOME,
        )
