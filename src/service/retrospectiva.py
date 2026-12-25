"""A retrospectiva: o ano de um conjunto de contas contado em destaques.

O painel mostra o ano mês a mês; a retrospectiva o resume no que vale
lembrar: quanto sobrou, o mês mais caro, para onde foi o dinheiro, o que
mudou em relação ao ano anterior, se o plano foi cumprido. Fecha o ano e
abre o planejamento do próximo.

Tudo derivado dos lançamentos, planos e metas: nada é guardado.
"""

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.orm.models import PROJETO_CONCLUIDO
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import PlanoCategoria as PlanoORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.painel.esquemas import ContaDoPainel
from src.painel.retrospectiva_esquemas import (
    CategoriaDaRetrospectiva,
    LancamentoDestaque,
    MesDestaque,
    PlanoDaRetrospectiva,
    RetrospectivaRead,
)
from src.painel.ritmo import ZERO
from src.service.painel import FUSO, ServicePainel, _arredondar, _chave, _inicio

CATEGORIAS_NA_RETROSPECTIVA = 5
# Variação pequena não é história: só conta subida ou descida a partir disto.
VARIACAO_MINIMA = Decimal("50")


class ServiceRetrospectiva:
    def __init__(self, session: Session) -> None:
        self.session = session

    def do_ano(self, usuario_id: UUID, ano: int, conta_ids: list[UUID] | None,
               hoje: date | None = None) -> RetrospectivaRead:
        disponiveis, escolhidas = ServicePainel(self.session).escolher(usuario_id, conta_ids)
        hoje = hoje or datetime.now(FUSO).date()
        fim = min(hoje, date(ano, 12, 31))
        lancamentos = self._lancamentos(escolhidas, ano) if escolhidas else []

        do_ano = [l for l in lancamentos if l["data"].year == ano and l["data"] <= fim]
        do_anterior = [l for l in lancamentos if l["data"].year == ano - 1]
        saidas = [l for l in do_ano if not l["credito"]]
        entradas = [l for l in do_ano if l["credito"]]

        total_entradas = sum((l["valor"] for l in entradas), ZERO)
        total_saidas = sum((l["valor"] for l in saidas), ZERO)
        resultado = total_entradas - total_saidas
        resultado_anterior = (
            sum((l["valor"] if l["credito"] else -l["valor"] for l in do_anterior), ZERO)
            if do_anterior else None
        )

        # Meses: do primeiro com lançamento até o último vivido.
        por_mes: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for l in saidas:
            por_mes[l["data"].month] += l["valor"]
        mes_mais_caro = mes_mais_leve = None
        if do_ano:
            primeiro = min(l["data"] for l in do_ano).month
            meses = range(primeiro, fim.month + 1)
            if por_mes:
                caro = max(meses, key=lambda m: (por_mes[m], -m))
                mes_mais_caro = MesDestaque(mes=caro, valor=_arredondar(por_mes[caro]))
            # O mês corrente ainda não acabou: não vale como "mais leve".
            fechados = [m for m in meses if ano < hoje.year or m < hoje.month]
            if len(fechados) > 1:
                leve = min(fechados, key=lambda m: (por_mes[m], m))
                mes_mais_leve = MesDestaque(mes=leve, valor=_arredondar(por_mes[leve]))

        categorias, cresceu, caiu = self._categorias(saidas, do_anterior, total_saidas)

        def destaque(itens: list[dict]) -> LancamentoDestaque | None:
            if not itens:
                return None
            l = max(itens, key=lambda l: (l["valor"], l["data"]))
            return LancamentoDestaque(descricao=l["descricao"], valor=_arredondar(l["valor"]),
                                      data=l["data"], categoria=l["categoria"])

        # Dias sem gastar, do primeiro lançamento do ano até hoje (ou 31/12).
        if do_ano:
            inicio = min(l["data"] for l in do_ano)
            considerados = (fim - inicio).days + 1
            com_gasto = {l["data"] for l in saidas}
            sem_gastar = considerados - len(com_gasto)
        else:
            considerados = sem_gastar = 0

        por_semana: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for l in saidas:
            por_semana[l["data"].weekday()] += l["valor"]
        dia_da_semana = max(por_semana, key=lambda d: (por_semana[d], -d)) if por_semana else None

        categorizadas = sum(
            1 for l in do_ano
            if l["categorizada_por"] == usuario_id and l["categorizada_em"] is not None
            and l["categorizada_em"].year == ano
        )

        metas, reservado = self._metas(escolhidas, ano) if escolhidas else ([], ZERO)
        plano = self._plano(escolhidas, ano, saidas) if escolhidas else None

        return RetrospectivaRead(
            ano=ano,
            completo=hoje > date(ano, 12, 31),
            disponiveis=[ContaDoPainel(id=c.id, nome=c.nome, tipo=c.tipo) for c in disponiveis],
            contas=escolhidas,
            lancamentos=len(do_ano),
            entradas=_arredondar(total_entradas),
            saidas=_arredondar(total_saidas),
            resultado=_arredondar(resultado),
            poupanca=(resultado / total_entradas).quantize(Decimal("0.0001")) if total_entradas else None,
            resultado_ano_anterior=_arredondar(resultado_anterior) if resultado_anterior is not None else None,
            mes_mais_caro=mes_mais_caro,
            mes_mais_leve=mes_mais_leve,
            categorias=categorias,
            cresceu=cresceu,
            caiu=caiu,
            maior_saida=destaque(saidas),
            maior_entrada=destaque(entradas),
            dias_sem_gastar=sem_gastar,
            dias_considerados=considerados,
            dia_da_semana=dia_da_semana,
            categorizadas_por_voce=categorizadas,
            metas_concluidas=metas,
            reservado_no_ano=_arredondar(reservado),
            plano=plano,
        )

    def _lancamentos(self, conta_ids: list[UUID], ano: int) -> list[dict]:
        local = func.timezone("America/Sao_Paulo", TransacaoORM.data_efetivacao)
        # Um lançamento ligado a duas contas do filtro conta uma vez só.
        ids = (
            select(TransaoContaORM.transacao_id)
            .where(TransaoContaORM.conta_id.in_(conta_ids))
            .distinct()
            .scalar_subquery()
        )
        linhas = self.session.execute(
            select(TransacaoORM.descricao, local, FinanceiraORM.valor, FinanceiraORM.credito,
                   CategoriaORM.nome, CategoriaORM.icone,
                   TransacaoORM.categorizada_por, TransacaoORM.categorizada_em)
            .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
            .outerjoin(CategoriaORM, CategoriaORM.id == TransacaoORM.categoria_id)
            .where(TransacaoORM.id.in_(ids),
                   TransacaoORM.data_efetivacao >= _inicio(ano - 1),
                   TransacaoORM.data_efetivacao < _inicio(ano + 1))
        ).all()
        return [
            {"descricao": d, "data": quando.date(), "valor": Decimal(v), "credito": c,
             "categoria": nome, "icone": icone, "categorizada_por": por, "categorizada_em": em}
            for d, quando, v, c, nome, icone, por, em in linhas
        ]

    def _categorias(self, saidas: list[dict], do_anterior: list[dict], total: Decimal):
        atual: dict[str, dict] = {}
        for l in saidas:
            if not l["categoria"]:
                continue
            item = atual.setdefault(_chave(l["categoria"]), {
                "nome": l["categoria"], "icone": l["icone"] or "etiqueta", "total": ZERO})
            item["total"] += l["valor"]
        anterior: dict[str, dict] = {}
        for l in do_anterior:
            if l["credito"] or not l["categoria"]:
                continue
            item = anterior.setdefault(_chave(l["categoria"]), {
                "nome": l["categoria"], "icone": l["icone"] or "etiqueta", "total": ZERO})
            item["total"] += l["valor"]

        def montar(chave: str) -> CategoriaDaRetrospectiva:
            base = atual.get(chave) or anterior[chave]
            valor = atual[chave]["total"] if chave in atual else ZERO
            return CategoriaDaRetrospectiva(
                nome=base["nome"], icone=base["icone"], total=_arredondar(valor),
                parte=(valor / total).quantize(Decimal("0.0001")) if total else ZERO,
                ano_anterior=_arredondar(anterior[chave]["total"] if chave in anterior else ZERO),
            )

        ordem = sorted(atual, key=lambda k: atual[k]["total"], reverse=True)
        top = [montar(k) for k in ordem[:CATEGORIAS_NA_RETROSPECTIVA]]

        cresceu = caiu = None
        if anterior:
            variacoes = {
                k: (atual[k]["total"] if k in atual else ZERO) - (anterior[k]["total"] if k in anterior else ZERO)
                for k in set(atual) | set(anterior)
            }
            maior = max(variacoes, key=lambda k: variacoes[k])
            menor = min(variacoes, key=lambda k: variacoes[k])
            if variacoes[maior] >= VARIACAO_MINIMA:
                cresceu = montar(maior)
            if -variacoes[menor] >= VARIACAO_MINIMA:
                caiu = montar(menor)
        return top, cresceu, caiu

    def _metas(self, conta_ids: list[UUID], ano: int) -> tuple[list[str], Decimal]:
        concluidas = list(self.session.scalars(
            select(ProjetoORM.nome)
            .where(ProjetoORM.conta_id.in_(conta_ids),
                   ProjetoORM.situacao == PROJETO_CONCLUIDO,
                   ProjetoORM.data_conclusao >= _inicio(ano),
                   ProjetoORM.data_conclusao < _inicio(ano + 1))
            .order_by(ProjetoORM.data_conclusao)
        ))
        reservado = self.session.scalar(
            select(func.coalesce(func.sum(ReservaORM.valor), 0))
            .join(ProjetoORM, ProjetoORM.id == ReservaORM.projeto_id)
            .where(ProjetoORM.conta_id.in_(conta_ids),
                   ReservaORM.feita_em >= _inicio(ano),
                   ReservaORM.feita_em < _inicio(ano + 1))
        ) or ZERO
        return concluidas, Decimal(reservado)

    def _plano(self, conta_ids: list[UUID], ano: int, saidas: list[dict]) -> PlanoDaRetrospectiva | None:
        planos = self.session.execute(
            select(CategoriaORM.nome, func.sum(PlanoORM.valor))
            .join(PlanoORM, PlanoORM.categoria_id == CategoriaORM.id)
            .where(PlanoORM.conta_id.in_(conta_ids), PlanoORM.ano == ano,
                   CategoriaORM.aplica_a != "credito")
            .group_by(CategoriaORM.nome)
        ).all()
        if not planos:
            return None
        gasto: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for l in saidas:
            if l["categoria"]:
                gasto[_chave(l["categoria"])] += l["valor"]
        planejado: dict[str, tuple[str, Decimal]] = {}
        for nome, valor in planos:
            chave = _chave(nome)
            anterior = planejado.get(chave, (nome, ZERO))[1]
            planejado[chave] = (nome, anterior + valor)
        dentro = [k for k, (_, v) in planejado.items() if gasto[k] <= v]
        estouradas = sorted(nome for k, (nome, v) in planejado.items() if gasto[k] > v)
        folga = sum((planejado[k][1] - gasto[k] for k in dentro), ZERO)
        return PlanoDaRetrospectiva(planejadas=len(planejado), dentro=len(dentro),
                                    estouradas=estouradas, folga=_arredondar(folga))
