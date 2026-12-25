"""O primeiro provedor: regras determinísticas sobre os dados da pessoa.

Nada aqui adivinha. Cada insight é uma conta que dá para conferir na tela
(somas do mês, prazos vencidos, filas paradas), e cada resposta da conversa
reconhece um assunto por palavras-chave e responde com números reais. O
que ele não reconhece, ele diz que não sabe e mostra o que sabe: melhor do
que inventar, e é exatamente o espaço que a inferência vai ocupar depois.
"""

import unicodedata
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, func, select

from src.inteligencia.tipos import Acao, Contexto, Insight, Resposta
from src.orm.models import (
    DECISAO_ABERTA,
    PAPEIS_DA_TESOURARIA,
    PAPEL_ADMINISTRADOR,
    PROJETO_ABERTO,
    TIPO_CONTA_PESSOAL,
    VOTANTES_ADMINISTRADORES,
)
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Decisao as DecisaoORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import RegraDecisao as RegraORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import Voto as VotoORM
from src.service.contribuicoes import FUSO, ServiceContribuicoes

NOME = "regras"
ZERO = Decimal(0)

# Uma categoria só "subiu" se subiu bastante E em dinheiro que importa:
# 300% sobre R$ 5 é ruído, não aviso.
ALTA_MINIMA = Decimal("0.30")
DIFERENCA_MINIMA = Decimal("100")
SEM_CATEGORIA_MINIMO = 5

MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)


def reais(valor: Decimal) -> str:
    """R$ 1.234,56 — o formato que a pessoa lê no resto do app."""
    sinal = "-" if valor < 0 else ""
    inteiro, centavos = f"{abs(valor):,.2f}".split(".")
    return f"{sinal}R$ {inteiro.replace(',', '.')},{centavos}"


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in sem_acento if not unicodedata.combining(c))


def _link_conta(conta_id: UUID, pessoal: bool) -> str:
    return "/minhas-financas" if pessoal else f"/contas/{conta_id}"


def _inicio(dia: date) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=FUSO)


class ProvedorRegras:
    nome = NOME

    # ------------------------------------------------------------ insights --

    def insights(self, contexto: Contexto) -> list[Insight]:
        achados: list[Insight] = []
        for conta, membro in contexto.vinculos:
            achados += self._categorias_em_alta(contexto, conta)
            achados += self._saldo_livre_negativo(contexto, conta)
            achados += self._sem_categoria(contexto, conta)
            if conta.tipo != TIPO_CONTA_PESSOAL:
                achados += self._contribuicoes(contexto, conta, membro)
                achados += self._decisoes(contexto, conta, membro)
                achados += self._projetos(contexto, conta, membro)
        return sorted(achados, key=lambda i: -i.peso)

    def _categorias_em_alta(self, ctx: Contexto, conta) -> list[Insight]:
        """Gasto do mês até hoje contra os mesmos dias do mês anterior."""
        hoje = ctx.hoje
        inicio_mes = hoje.replace(day=1)
        anterior = (inicio_mes - timedelta(days=1)).replace(day=1)
        # Mesmo número de dias, sem passar do fim do mês anterior.
        fim_anterior = min(anterior + (hoje - inicio_mes), inicio_mes - timedelta(days=1))

        atual = self._gastos_por_categoria(ctx, conta.id, inicio_mes, hoje)
        passado = self._gastos_por_categoria(ctx, conta.id, anterior, fim_anterior)
        achados = []
        for nome, valor in atual.items():
            antes = passado.get(nome, ZERO)
            if nome is None or antes <= 0:
                continue
            diferenca = valor - antes
            if diferenca < DIFERENCA_MINIMA or diferenca / antes < ALTA_MINIMA:
                continue
            alta = int((diferenca / antes) * 100)
            achados.append(
                Insight(
                    chave=f"categoria-alta:{conta.id}:{nome}:{inicio_mes:%Y-%m}",
                    tipo="alerta",
                    titulo=f"{nome} subiu {alta}%",
                    texto=(
                        f"Até o dia {hoje.day}, foram {reais(valor)} em {nome}, contra "
                        f"{reais(antes)} no mesmo período de {MESES[anterior.month - 1]}."
                    ),
                    provedor=NOME,
                    conta_id=conta.id,
                    conta_nome=conta.nome,
                    acao=Acao("Ver lançamentos", "/transacoes"),
                    peso=60 + min(alta, 100) // 10,
                )
            )
        return achados

    def _gastos_por_categoria(
        self, ctx: Contexto, conta_id: UUID, de: date, ate: date
    ) -> dict[str | None, Decimal]:
        stmt = (
            select(CategoriaORM.nome, func.sum(FinanceiraORM.valor))
            .select_from(TransacaoORM)
            .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
            .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
            .outerjoin(CategoriaORM, CategoriaORM.id == TransacaoORM.categoria_id)
            .where(
                TransaoContaORM.conta_id == conta_id,
                FinanceiraORM.credito.is_(False),
                TransacaoORM.data_efetivacao >= _inicio(de),
                TransacaoORM.data_efetivacao < _inicio(ate + timedelta(days=1)),
            )
            .group_by(CategoriaORM.nome)
        )
        return {nome: total for nome, total in ctx.session.execute(stmt)}

    def _saldo_e_reservado(self, ctx: Contexto, conta_id: UUID) -> tuple[Decimal, Decimal]:
        com_sinal = case(
            (FinanceiraORM.credito.is_(True), FinanceiraORM.valor),
            else_=-FinanceiraORM.valor,
        )
        saldo = ctx.session.scalar(
            select(func.coalesce(func.sum(com_sinal), 0))
            .select_from(TransaoContaORM)
            .join(FinanceiraORM, FinanceiraORM.transacao == TransaoContaORM.transacao_id)
            .where(TransaoContaORM.conta_id == conta_id)
        )
        reservado = ctx.session.scalar(
            select(func.coalesce(func.sum(ReservaORM.valor), 0))
            .join(ProjetoORM, ProjetoORM.id == ReservaORM.projeto_id)
            .where(ProjetoORM.conta_id == conta_id, ProjetoORM.situacao == PROJETO_ABERTO)
        )
        return Decimal(saldo), Decimal(reservado)

    def _saldo_livre_negativo(self, ctx: Contexto, conta) -> list[Insight]:
        saldo, reservado = self._saldo_e_reservado(ctx, conta.id)
        if reservado <= 0 or saldo - reservado >= 0:
            return []
        return [
            Insight(
                chave=f"livre-negativo:{conta.id}:{ctx.hoje:%Y-%m}",
                tipo="alerta",
                titulo="As reservas passaram do saldo",
                texto=(
                    f"O saldo é {reais(saldo)}, mas {reais(reservado)} estão reservados "
                    f"para projetos. Faltam {reais(reservado - saldo)} para cobrir tudo."
                ),
                provedor=NOME,
                conta_id=conta.id,
                conta_nome=conta.nome,
                acao=Acao("Ver projetos", "/projetos"),
                peso=90,
            )
        ]

    def _sem_categoria(self, ctx: Contexto, conta) -> list[Insight]:
        inicio_mes = ctx.hoje.replace(day=1)
        quantos = ctx.session.scalar(
            select(func.count())
            .select_from(TransacaoORM)
            .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
            .where(
                TransaoContaORM.conta_id == conta.id,
                TransacaoORM.categoria_id.is_(None),
                TransacaoORM.data_efetivacao >= _inicio(inicio_mes),
            )
        )
        if quantos < SEM_CATEGORIA_MINIMO:
            return []
        return [
            Insight(
                chave=f"sem-categoria:{conta.id}:{inicio_mes:%Y-%m}",
                tipo="sugestao",
                titulo=f"{quantos} lançamentos sem categoria",
                texto=(
                    "Categorizar deixa os resumos e os avisos de gasto mais "
                    "certeiros. Uma regra de importação pode fazer isso sozinha."
                ),
                provedor=NOME,
                conta_id=conta.id,
                conta_nome=conta.nome,
                acao=Acao("Categorizar", "/transacoes"),
                peso=20,
            )
        ]

    def _contribuicoes(self, ctx: Contexto, conta, membro) -> list[Insight]:
        if not conta.contribuicao_valor:
            return []
        servico = ServiceContribuicoes(ctx.session)
        achados = []
        atrasadas = [
            c for c in servico.minhas(conta.id, ctx.usuario_id) if c.situacao == "atrasado"
        ]
        if atrasadas:
            falta = sum((c.falta for c in atrasadas), ZERO)
            meses = ", ".join(MESES[c.competencia.month - 1] for c in reversed(atrasadas))
            achados.append(
                Insight(
                    chave=f"contribuicao-atrasada:{conta.id}:{atrasadas[0].competencia:%Y-%m}",
                    tipo="alerta",
                    titulo="Contribuição atrasada",
                    texto=f"Falta pagar {reais(falta)} ({meses}).",
                    provedor=NOME,
                    conta_id=conta.id,
                    conta_nome=conta.nome,
                    acao=Acao("Pagar", f"/contas/{conta.id}"),
                    peso=80,
                )
            )
        if membro.papel in PAPEIS_DA_TESOURARIA:
            fila = servico.fila(conta.id)
            if fila:
                achados.append(
                    Insight(
                        chave=f"fila-tesouraria:{conta.id}:{ctx.hoje:%Y-%m-%d}",
                        tipo="sugestao",
                        titulo=f"{len(fila)} pagamento(s) para conferir",
                        texto=(
                            "Membros declararam contribuições que só entram no saldo "
                            "depois que a tesouraria confirma."
                        ),
                        provedor=NOME,
                        conta_id=conta.id,
                        conta_nome=conta.nome,
                        acao=Acao("Conferir", f"/contas/{conta.id}"),
                        peso=70,
                    )
                )
        return achados

    def _decisoes(self, ctx: Contexto, conta, membro) -> list[Insight]:
        pendentes = self._decisoes_sem_meu_voto(ctx, conta, membro)
        if not pendentes:
            return []
        mais_urgente = min(pendentes, key=lambda d: d.data_limite)
        prazo = mais_urgente.data_limite.astimezone(FUSO).date()
        return [
            Insight(
                chave=f"votar:{conta.id}:{mais_urgente.id}",
                tipo="sugestao",
                titulo=(
                    "Uma decisão espera o seu voto"
                    if len(pendentes) == 1
                    else f"{len(pendentes)} decisões esperam o seu voto"
                ),
                texto=f"“{mais_urgente.titulo}” fecha em {prazo:%d/%m}.",
                provedor=NOME,
                conta_id=conta.id,
                conta_nome=conta.nome,
                acao=Acao("Votar", "/decisoes"),
                peso=75,
            )
        ]

    def _decisoes_sem_meu_voto(self, ctx: Contexto, conta, membro) -> list[DecisaoORM]:
        abertas = ctx.session.scalars(
            select(DecisaoORM).where(
                DecisaoORM.conta_id == conta.id, DecisaoORM.situacao == DECISAO_ABERTA
            )
        ).all()
        votadas = set(
            ctx.session.scalars(
                select(VotoORM.decisao_id).where(VotoORM.membro_id == membro.id)
            )
        )
        pendentes = []
        for decisao in abertas:
            if decisao.id in votadas:
                continue
            regra = decisao.regra
            if regra is None and conta.regras_decisao_id is not None:
                regra = ctx.session.get(RegraORM, conta.regras_decisao_id)
            so_admins = regra is not None and regra.quem_vota == VOTANTES_ADMINISTRADORES
            if so_admins and membro.papel != PAPEL_ADMINISTRADOR:
                continue
            pendentes.append(decisao)
        return pendentes

    def _projetos(self, ctx: Contexto, conta, membro) -> list[Insight]:
        """Projeto com o alvo já reservado: a tesouraria pode concluir."""
        if membro.papel not in PAPEIS_DA_TESOURARIA:
            return []
        achados = []
        for projeto, reservado in self._projetos_abertos(ctx, conta.id):
            if projeto.valor_alvo and reservado >= projeto.valor_alvo:
                achados.append(
                    Insight(
                        chave=f"projeto-completo:{projeto.id}",
                        tipo="observacao",
                        titulo=f"“{projeto.nome}” já tem o valor todo",
                        texto=(
                            f"{reais(reservado)} reservados de {reais(projeto.valor_alvo)}. "
                            "Quando a compra acontecer, é só concluir o projeto."
                        ),
                        provedor=NOME,
                        conta_id=conta.id,
                        conta_nome=conta.nome,
                        acao=Acao("Ver projeto", "/projetos"),
                        peso=40,
                    )
                )
        return achados

    def _projetos_abertos(self, ctx: Contexto, conta_id: UUID):
        reservado = (
            select(func.coalesce(func.sum(ReservaORM.valor), 0))
            .where(ReservaORM.projeto_id == ProjetoORM.id)
            .scalar_subquery()
        )
        return ctx.session.execute(
            select(ProjetoORM, reservado)
            .where(ProjetoORM.conta_id == conta_id, ProjetoORM.situacao == PROJETO_ABERTO)
            .order_by(ProjetoORM.data_criacao)
        ).all()

    # ----------------------------------------------------------- conversa --

    SUGESTOES = (
        "Qual é o meu saldo?",
        "Onde gastei mais este mês?",
        "Tenho contribuição para pagar?",
        "Como estão os projetos?",
        "Tem decisão esperando meu voto?",
        "O que você me recomenda?",
    )

    def responder(self, pergunta: str, contexto: Contexto) -> Resposta | None:
        texto = normalizar(pergunta)
        assuntos = (
            (("saldo", "quanto tenho", "dinheiro", "livre"), self._sobre_saldo),
            (("gast", "despes", "categoria", "onde foi"), self._sobre_gastos),
            (("contribu", "mensalidade", "devo", "pagar", "atrasad"), self._sobre_contribuicoes),
            (("projeto", "reserv", "meta", "objetivo"), self._sobre_projetos),
            (("decis", "vot", "votac"), self._sobre_decisoes),
            (("recomend", "dica", "sugest", "insight", "como estou", "resumo", "alerta"),
             self._sobre_insights),
        )
        for palavras, responder in assuntos:
            if any(p in texto for p in palavras):
                return responder(contexto)
        if any(p in texto for p in ("oi", "ola", "bom dia", "boa tarde", "boa noite", "ajuda")):
            return self._apresentacao()
        return None

    def nao_entendi(self) -> Resposta:
        return Resposta(
            texto=(
                "Ainda não sei responder isso. Por enquanto entendo perguntas sobre "
                "saldo, gastos do mês, contribuições, projetos, decisões e recomendações. "
                "Perguntas livres chegam com as análises avançadas."
            ),
            provedor=NOME,
            sugestoes=list(self.SUGESTOES[:4]),
        )

    def _apresentacao(self) -> Resposta:
        return Resposta(
            texto=(
                "Oi! Eu olho os seus lançamentos, projetos, contribuições e decisões "
                "e aviso o que merece atenção. Pergunte, por exemplo:"
            ),
            provedor=NOME,
            sugestoes=list(self.SUGESTOES),
        )

    def _sobre_saldo(self, ctx: Contexto) -> Resposta:
        linhas, acoes = [], []
        for conta, _ in ctx.vinculos:
            saldo, reservado = self._saldo_e_reservado(ctx, conta.id)
            linha = f"• {conta.nome}: {reais(saldo)}"
            if reservado > 0:
                linha += f" ({reais(saldo - reservado)} livres, {reais(reservado)} reservados)"
            linhas.append(linha)
            pessoal = conta.tipo == TIPO_CONTA_PESSOAL
            if len(acoes) < 3:
                acoes.append(Acao(f"Abrir {conta.nome}", _link_conta(conta.id, pessoal)))
        return Resposta(
            texto="Saldos agora:\n" + "\n".join(linhas),
            provedor=NOME,
            acoes=acoes,
            sugestoes=["Onde gastei mais este mês?", "Como estão os projetos?"],
        )

    def _sobre_gastos(self, ctx: Contexto) -> Resposta:
        inicio_mes = ctx.hoje.replace(day=1)
        totais: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for conta, _ in ctx.vinculos:
            for nome, valor in self._gastos_por_categoria(ctx, conta.id, inicio_mes, ctx.hoje).items():
                totais[nome or "Sem categoria"] += valor
        mes = MESES[ctx.hoje.month - 1]
        if not totais:
            return Resposta(
                texto=f"Não encontrei saídas em {mes} até agora.",
                provedor=NOME,
                acoes=[Acao("Lançar", "/transacoes")],
            )
        total = sum(totais.values(), ZERO)
        maiores = sorted(totais.items(), key=lambda kv: -kv[1])[:5]
        linhas = [f"• {nome}: {reais(valor)} ({int(valor / total * 100)}%)" for nome, valor in maiores]
        alcance = "neste caixa" if ctx.foco else "somando tudo o que você vê"
        return Resposta(
            texto=f"Em {mes}, {alcance}, saíram {reais(total)}. As maiores categorias:\n"
            + "\n".join(linhas),
            provedor=NOME,
            acoes=[Acao("Ver lançamentos", "/transacoes")],
            sugestoes=["O que você me recomenda?", "Qual é o meu saldo?"],
        )

    def _sobre_contribuicoes(self, ctx: Contexto) -> Resposta:
        servico = ServiceContribuicoes(ctx.session)
        linhas, acoes = [], []
        for conta, _ in ctx.vinculos:
            if conta.tipo == TIPO_CONTA_PESSOAL or not conta.contribuicao_valor:
                continue
            pendentes = [
                c for c in servico.minhas(conta.id, ctx.usuario_id)
                if c.situacao in ("atrasado", "a_vencer", "parcial")
            ]
            if pendentes:
                falta = sum((c.falta for c in pendentes), ZERO)
                atrasado = any(c.situacao == "atrasado" for c in pendentes)
                linhas.append(
                    f"• {conta.nome}: {reais(falta)} em aberto"
                    + (" (com atraso)" if atrasado else "")
                )
                acoes.append(Acao(f"Pagar em {conta.nome}", f"/contas/{conta.id}"))
            else:
                linhas.append(f"• {conta.nome}: tudo em dia")
        if not linhas:
            return Resposta(
                texto="Nenhum dos seus caixas cobra contribuição mensal.",
                provedor=NOME,
            )
        return Resposta(
            texto="Suas contribuições:\n" + "\n".join(linhas),
            provedor=NOME,
            acoes=acoes[:3],
        )

    def _sobre_projetos(self, ctx: Contexto) -> Resposta:
        linhas = []
        for conta, _ in ctx.vinculos:
            for projeto, reservado in self._projetos_abertos(ctx, conta.id):
                reservado = Decimal(reservado)
                if projeto.valor_alvo:
                    pct = int(min(reservado / projeto.valor_alvo, 1) * 100)
                    linhas.append(
                        f"• {projeto.nome} ({conta.nome}): {reais(reservado)} de "
                        f"{reais(projeto.valor_alvo)}, {pct}%"
                    )
                else:
                    linhas.append(f"• {projeto.nome} ({conta.nome}): {reais(reservado)} reservados")
        if not linhas:
            return Resposta(
                texto="Não há projetos em aberto.",
                provedor=NOME,
                acoes=[Acao("Criar um projeto", "/projetos")],
            )
        return Resposta(
            texto="Projetos em aberto:\n" + "\n".join(linhas),
            provedor=NOME,
            acoes=[Acao("Ver projetos", "/projetos")],
        )

    def _sobre_decisoes(self, ctx: Contexto) -> Resposta:
        linhas = []
        for conta, membro in ctx.vinculos:
            if conta.tipo == TIPO_CONTA_PESSOAL:
                continue
            for decisao in self._decisoes_sem_meu_voto(ctx, conta, membro):
                prazo = decisao.data_limite.astimezone(FUSO).date()
                linhas.append(f"• {decisao.titulo} ({conta.nome}), até {prazo:%d/%m}")
        if not linhas:
            return Resposta(texto="Nenhuma decisão espera o seu voto agora.", provedor=NOME)
        return Resposta(
            texto="Esperando o seu voto:\n" + "\n".join(linhas),
            provedor=NOME,
            acoes=[Acao("Votar", "/decisoes")],
        )

    def _sobre_insights(self, ctx: Contexto) -> Resposta:
        achados = self.insights(ctx)[:4]
        if not achados:
            return Resposta(
                texto="Está tudo tranquilo: nada pedindo atenção agora.",
                provedor=NOME,
                sugestoes=["Onde gastei mais este mês?", "Como estão os projetos?"],
            )
        linhas = [f"• {i.titulo}: {i.texto}" for i in achados]
        acoes = [i.acao for i in achados if i.acao][:3]
        return Resposta(
            texto="O que merece atenção:\n" + "\n".join(linhas),
            provedor=NOME,
            acoes=acoes,
        )
