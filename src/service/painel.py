"""O painel anual: o ano inteiro de um conjunto de contas, mês a mês.

O Gefi acredita em planejar o ano, não o mês. Por isso o painel é anual:
mostra o que já aconteceu, compara com o ano anterior e com o plano, e
projeta até dezembro pelo ritmo atual (src/painel/ritmo.py). O ano
seguinte também abre: todo ele previsto, para planejar.

Tudo derivado dos lançamentos, como o saldo: nada é guardado.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, extract, func, select
from sqlalchemy.orm import Session

from src.orm.models import PROJETO_ABERTO
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Membros as MembroORM
from src.orm.models import PlanoCategoria as PlanoORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.painel.esquemas import (
    CategoriaDoPainel,
    ContaDoPainel,
    MesDoPainel,
    MetaDoPainel,
    PainelAnualRead,
    TotaisDoPainel,
)
from src.painel.ritmo import ZERO, meses_vividos, projetar
from src.service.erros import NaoEncontradoError

FUSO = timezone(timedelta(hours=-3))
CATEGORIAS_NO_PAINEL = 8


def _inicio(ano: int) -> datetime:
    return datetime(ano, 1, 1, tzinfo=FUSO)


def _arredondar(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(Decimal("0.01"))


def _chave(nome: str | None) -> str | None:
    # Categorias com o mesmo nome em contas diferentes viram uma só.
    return (nome or "").strip().lower() or None


class ServicePainel:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _disponiveis(self, usuario_id: UUID) -> list[ContaORM]:
        return list(self.session.scalars(
            select(ContaORM)
            .join(MembroORM, MembroORM.conta == ContaORM.id)
            .where(MembroORM.membro == usuario_id)
            .order_by(ContaORM.tipo.desc(), ContaORM.data_criacao)
        ))

    def escolher(self, usuario_id: UUID, conta_ids: list[UUID] | None) -> tuple[list[ContaORM], list[UUID]]:
        """As contas do usuário e, entre elas, as do filtro (sem filtro: todas)."""
        disponiveis = self._disponiveis(usuario_id)
        minhas = {c.id for c in disponiveis}
        if conta_ids:
            # Conta de que não sou membro não existe para mim (como em garantir).
            if any(c not in minhas for c in conta_ids):
                raise NaoEncontradoError("Conta não encontrada")
            return disponiveis, list(dict.fromkeys(conta_ids))
        return disponiveis, [c.id for c in disponiveis]

    def anual(self, usuario_id: UUID, ano: int, conta_ids: list[UUID] | None,
              hoje: date | None = None) -> PainelAnualRead:
        disponiveis, escolhidas = self.escolher(usuario_id, conta_ids)

        hoje = hoje or datetime.now(FUSO).date()
        mes_atual = hoje.month if hoje.year == ano else None
        vividos = meses_vividos(ano, hoje)

        if escolhidas:
            por_mes, anterior, saldo_inicial, sem_categoria = self._movimento(escolhidas, ano)
            saidas_cat, entradas_cat = self._categorias(escolhidas, ano, hoje)
            metas = self._metas(escolhidas)
        else:
            por_mes, anterior, saldo_inicial, sem_categoria = {}, {}, ZERO, 0
            saidas_cat, entradas_cat, metas = [], [], []

        def lado(fonte: dict, i: int) -> dict[int, Decimal]:
            return {m: v[i] for m, v in fonte.items()}

        media_entradas, entradas_projetadas = projetar(ano, hoje, lado(por_mes, 0), lado(anterior, 0))
        media_saidas, saidas_projetadas = projetar(ano, hoje, lado(por_mes, 1), lado(anterior, 1))

        meses: list[MesDoPainel] = []
        saldo = saldo_inicial
        total_entradas = total_saidas = ZERO
        for mes in range(1, 13):
            previsto = mes > vividos
            if previsto:
                entradas, saidas = media_entradas, media_saidas
            else:
                entradas, saidas = por_mes.get(mes, (ZERO, ZERO))
                total_entradas += entradas
                total_saidas += saidas
            saldo += entradas - saidas
            ent_ant, sai_ant = anterior.get(mes, (ZERO, ZERO))
            meses.append(MesDoPainel(
                mes=mes,
                entradas=_arredondar(entradas),
                saidas=_arredondar(saidas),
                resultado=_arredondar(entradas - saidas),
                saldo_final=_arredondar(saldo),
                previsto=previsto,
                entradas_ano_anterior=_arredondar(ent_ant),
                saidas_ano_anterior=_arredondar(sai_ant),
            ))

        resultado = total_entradas - total_saidas
        return PainelAnualRead(
            ano=ano,
            mes_atual=mes_atual,
            disponiveis=[ContaDoPainel(id=c.id, nome=c.nome, tipo=c.tipo) for c in disponiveis],
            contas=escolhidas,
            totais=TotaisDoPainel(
                entradas=_arredondar(total_entradas),
                saidas=_arredondar(total_saidas),
                resultado=_arredondar(resultado),
                media_saidas=_arredondar(total_saidas / vividos) if vividos else _arredondar(media_saidas),
                poupanca=(resultado / total_entradas).quantize(Decimal("0.0001")) if total_entradas else None,
                saldo_inicial=_arredondar(saldo_inicial),
                saldo_final=meses[-1].saldo_final,
                entradas_projetadas=_arredondar(entradas_projetadas),
                saidas_projetadas=_arredondar(saidas_projetadas),
                sem_categoria=sem_categoria,
            ),
            meses=meses,
            saidas_por_categoria=saidas_cat,
            entradas_por_categoria=entradas_cat,
            metas=metas,
        )

    def _base(self, conta_ids: list[UUID]):
        return (
            select()
            .select_from(TransaoContaORM)
            .join(TransacaoORM, TransacaoORM.id == TransaoContaORM.transacao_id)
            .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
            .where(TransaoContaORM.conta_id.in_(conta_ids))
        )

    def _movimento(self, conta_ids: list[UUID], ano: int):
        local = func.timezone("America/Sao_Paulo", TransacaoORM.data_efetivacao)
        entrada = func.sum(case((FinanceiraORM.credito.is_(True), FinanceiraORM.valor), else_=0))
        saida = func.sum(case((FinanceiraORM.credito.is_(False), FinanceiraORM.valor), else_=0))
        ano_col = extract("year", local)
        mes_col = extract("month", local)
        linhas = self.session.execute(
            self._base(conta_ids)
            .add_columns(ano_col, mes_col, entrada, saida)
            .where(TransacaoORM.data_efetivacao >= _inicio(ano - 1),
                   TransacaoORM.data_efetivacao < _inicio(ano + 1))
            .group_by(ano_col, mes_col)
        ).all()
        por_mes: dict[int, tuple[Decimal, Decimal]] = {}
        anterior: dict[int, tuple[Decimal, Decimal]] = {}
        for a, m, e, s in linhas:
            (por_mes if int(a) == ano else anterior)[int(m)] = (e or ZERO, s or ZERO)

        com_sinal = case((FinanceiraORM.credito.is_(True), FinanceiraORM.valor), else_=-FinanceiraORM.valor)
        saldo_inicial = self.session.scalar(
            self._base(conta_ids).add_columns(func.coalesce(func.sum(com_sinal), 0))
            .where(TransacaoORM.data_efetivacao < _inicio(ano))
        ) or ZERO
        sem_categoria = self.session.scalar(
            self._base(conta_ids).add_columns(func.count(func.distinct(TransacaoORM.id)))
            .where(TransacaoORM.data_efetivacao >= _inicio(ano),
                   TransacaoORM.data_efetivacao < _inicio(ano + 1),
                   TransacaoORM.categoria_id.is_(None))
        ) or 0
        return por_mes, anterior, Decimal(saldo_inicial), sem_categoria

    def _categorias(self, conta_ids: list[UUID], ano: int, hoje: date):
        local = func.timezone("America/Sao_Paulo", TransacaoORM.data_efetivacao)
        ano_col, mes_col = extract("year", local), extract("month", local)
        linhas = self.session.execute(
            self._base(conta_ids)
            .outerjoin(CategoriaORM, CategoriaORM.id == TransacaoORM.categoria_id)
            .add_columns(FinanceiraORM.credito, CategoriaORM.id, CategoriaORM.nome, CategoriaORM.icone,
                         ano_col, mes_col, func.sum(FinanceiraORM.valor))
            .where(TransacaoORM.data_efetivacao >= _inicio(ano - 1),
                   TransacaoORM.data_efetivacao < _inicio(ano + 1))
            .group_by(FinanceiraORM.credito, CategoriaORM.id, CategoriaORM.nome, CategoriaORM.icone, ano_col, mes_col)
        ).all()

        def novo(cid, nome, icone):
            return {"categoria_id": cid, "nome": nome or "Sem categoria", "icone": icone or "etiqueta",
                    "ano": defaultdict(lambda: ZERO), "anterior": defaultdict(lambda: ZERO), "planejado": None}

        lados: dict[bool, dict] = {True: {}, False: {}}
        for credito, cid, nome, icone, a, mes, valor in linhas:
            item = lados[credito].setdefault(_chave(nome), novo(cid, nome, icone))
            item["ano" if int(a) == ano else "anterior"][int(mes)] += valor

        # Os planos das contas escolhidas, mesmo de categoria ainda sem gasto.
        planos = self.session.execute(
            select(CategoriaORM.id, CategoriaORM.nome, CategoriaORM.icone, CategoriaORM.aplica_a,
                   func.sum(PlanoORM.valor))
            .join(PlanoORM, PlanoORM.categoria_id == CategoriaORM.id)
            .where(PlanoORM.conta_id.in_(conta_ids), PlanoORM.ano == ano)
            .group_by(CategoriaORM.id, CategoriaORM.nome, CategoriaORM.icone, CategoriaORM.aplica_a)
        ).all()
        for cid, nome, icone, aplica_a, valor in planos:
            chave = _chave(nome)
            if aplica_a == "credito" or (aplica_a == "ambas" and chave in lados[True] and chave not in lados[False]):
                credito = True
            else:
                credito = False
            item = lados[credito].setdefault(chave, novo(cid, nome, icone))
            item["planejado"] = (item["planejado"] or ZERO) + valor

        def montar(itens: dict) -> list[CategoriaDoPainel]:
            prontas = []
            for i in itens.values():
                media, projetado = projetar(ano, hoje, dict(i["ano"]), dict(i["anterior"]))
                prontas.append(CategoriaDoPainel(
                    categoria_id=i["categoria_id"], nome=i["nome"], icone=i["icone"],
                    total=_arredondar(sum(i["ano"].values(), ZERO)),
                    por_mes=[_arredondar(i["ano"][m]) for m in range(1, 13)],
                    media_mensal=_arredondar(media),
                    projetado=_arredondar(projetado),
                    planejado=_arredondar(i["planejado"]) if i["planejado"] is not None else None,
                    ano_anterior=_arredondar(sum(i["anterior"].values(), ZERO)),
                ))
            prontas.sort(key=lambda c: max(c.total, c.projetado, c.planejado or ZERO), reverse=True)
            if len(prontas) <= CATEGORIAS_NO_PAINEL:
                return prontas
            # O resto vira "Outras": uma cor por categoria só funciona com poucas.
            # Categoria com plano não some no "Outras": o plano precisa aparecer.
            fixas = [c for c in prontas if c.planejado is not None]
            demais = [c for c in prontas if c.planejado is None]
            vagas = max(CATEGORIAS_NO_PAINEL - 1 - len(fixas), 0)
            mostradas = sorted(fixas + demais[:vagas], key=lambda c: max(c.total, c.projetado, c.planejado or ZERO), reverse=True)
            resto = demais[vagas:]
            if not resto:
                return mostradas
            outras = CategoriaDoPainel(
                categoria_id=None, nome="Outras", icone="etiqueta",
                total=sum((c.total for c in resto), ZERO),
                por_mes=[sum((c.por_mes[m] for c in resto), ZERO) for m in range(12)],
                media_mensal=sum((c.media_mensal for c in resto), ZERO),
                projetado=sum((c.projetado for c in resto), ZERO),
                planejado=None,
                ano_anterior=sum((c.ano_anterior for c in resto), ZERO),
            )
            return mostradas + [outras]

        return montar(lados[False]), montar(lados[True])

    def _metas(self, conta_ids: list[UUID]) -> list[MetaDoPainel]:
        linhas = self.session.execute(
            select(ProjetoORM.id, ProjetoORM.nome, ContaORM.nome, ProjetoORM.valor_alvo,
                   func.coalesce(func.sum(ReservaORM.valor), 0))
            .join(ContaORM, ContaORM.id == ProjetoORM.conta_id)
            .outerjoin(ReservaORM, ReservaORM.projeto_id == ProjetoORM.id)
            .where(ProjetoORM.conta_id.in_(conta_ids), ProjetoORM.situacao == PROJETO_ABERTO)
            .group_by(ProjetoORM.id, ProjetoORM.nome, ContaORM.nome, ProjetoORM.valor_alvo)
            .order_by(ProjetoORM.data_criacao)
        ).all()
        return [
            MetaDoPainel(id=i, nome=n, conta_nome=c,
                         valor_alvo=_arredondar(a) if a is not None else None,
                         reservado=_arredondar(r))
            for i, n, c, a, r in linhas
        ]
