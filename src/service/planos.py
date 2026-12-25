"""Plano do ano por categoria: definir, comparar com o ritmo e avisar.

Quem define: em "Minhas finanças", a própria pessoa; num caixa, a
tesouraria (o plano compromete o dinheiro do grupo). Todos os membros veem.
"""

import logging
from collections import defaultdict
from datetime import date, datetime
from decimal import ROUND_CEILING, Decimal
from uuid import UUID

from sqlalchemy import extract, func, or_, select
from sqlalchemy.orm import Session

from src.orm.models import CATEGORIA_CREDITO
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Membros as MembroORM
from src.orm.models import PlanoCategoria as PlanoORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import TIPO_CONTA_PESSOAL, agora
from src.painel.planos_esquemas import ItemDoPlano, PlanoDaContaRead
from src.painel.ritmo import ZERO, meses_vividos, projetar
from src.service import notificacoes
from src.service.autorizacao import Permissao, garantir
from src.service.erros import NaoEncontradoError, ProibidoError
from src.service.painel import FUSO, _inicio

logger = logging.getLogger("gefi.planos")

SAIDA = "saida"
ENTRADA = "entrada"
# Antes disto o ritmo é ruído: um mês só não diz aonde o ano vai.
MESES_PARA_AVISAR_RITMO = 2


def _hoje() -> date:
    return datetime.now(FUSO).date()


def _redondo(valor: Decimal) -> Decimal:
    """Sugestão de plano: para cima, de 10 em 10."""
    return (valor / 10).quantize(Decimal(1), rounding=ROUND_CEILING) * 10


def movimento_por_categoria(session: Session, conta_ids: list[UUID], ano: int):
    """{(conta, categoria, credito): {ano: {mes: valor}}} de ano-1 e ano."""
    local = func.timezone("America/Sao_Paulo", TransacaoORM.data_efetivacao)
    ano_col, mes_col = extract("year", local), extract("month", local)
    linhas = session.execute(
        select(TransaoContaORM.conta_id, TransacaoORM.categoria_id, FinanceiraORM.credito,
               ano_col, mes_col, func.sum(FinanceiraORM.valor))
        .select_from(TransaoContaORM)
        .join(TransacaoORM, TransacaoORM.id == TransaoContaORM.transacao_id)
        .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
        .where(TransaoContaORM.conta_id.in_(conta_ids),
               TransacaoORM.categoria_id.is_not(None),
               TransacaoORM.data_efetivacao >= _inicio(ano - 1),
               TransacaoORM.data_efetivacao < _inicio(ano + 1))
        .group_by(TransaoContaORM.conta_id, TransacaoORM.categoria_id, FinanceiraORM.credito, ano_col, mes_col)
    ).all()
    dados: dict = defaultdict(lambda: defaultdict(dict))
    for conta, categoria, credito, a, m, valor in linhas:
        dados[(conta, categoria, credito)][int(a)][int(m)] = valor
    return dados


def _lado(categoria: CategoriaORM, movimento: dict, conta_id: UUID) -> str:
    if categoria.aplica_a == CATEGORIA_CREDITO:
        return ENTRADA
    if categoria.aplica_a == "ambas":
        so_credito = (conta_id, categoria.id, True) in movimento and (conta_id, categoria.id, False) not in movimento
        return ENTRADA if so_credito else SAIDA
    return SAIDA


class ServicePlanos:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _pode_editar(self, conta_id: UUID, usuario_id: UUID) -> bool:
        conta = self.session.get(ContaORM, conta_id)
        if conta.tipo == TIPO_CONTA_PESSOAL:
            return True
        try:
            garantir(self.session, Permissao.MOVIMENTAR, conta_id, usuario_id)
            return True
        except ProibidoError:
            return False

    def _exigir_edicao(self, conta_id: UUID, usuario_id: UUID) -> None:
        garantir(self.session, Permissao.VER_CONTA, conta_id, usuario_id)
        if not self._pode_editar(conta_id, usuario_id):
            raise ProibidoError("Neste caixa, só a tesouraria define o plano do ano")

    def ver(self, conta_id: UUID, ano: int, usuario_id: UUID, hoje: date | None = None) -> PlanoDaContaRead:
        garantir(self.session, Permissao.VER_CONTA, conta_id, usuario_id)
        hoje = hoje or _hoje()
        categorias = self.session.scalars(
            select(CategoriaORM)
            .where(or_(CategoriaORM.conta_id == conta_id, CategoriaORM.conta_id.is_(None)))
            .order_by(CategoriaORM.nome)
        ).all()
        planos = {
            p.categoria_id: p.valor
            for p in self.session.scalars(
                select(PlanoORM).where(PlanoORM.conta_id == conta_id, PlanoORM.ano == ano)
            )
        }
        movimento = movimento_por_categoria(self.session, [conta_id], ano)
        itens = []
        for categoria in categorias:
            lado = _lado(categoria, movimento, conta_id)
            serie = movimento.get((conta_id, categoria.id, lado == ENTRADA), {})
            do_ano, do_anterior = serie.get(ano, {}), serie.get(ano - 1, {})
            _, projetado = projetar(ano, hoje, do_ano, do_anterior)
            itens.append(ItemDoPlano(
                categoria_id=categoria.id,
                nome=categoria.nome,
                icone=categoria.icone,
                lado=lado,
                planejado=planos.get(categoria.id),
                realizado=sum(do_ano.values(), ZERO).quantize(Decimal("0.01")),
                projetado=projetado.quantize(Decimal("0.01")),
                ano_anterior=sum(do_anterior.values(), ZERO).quantize(Decimal("0.01")),
                sugestao=_redondo(projetado) if projetado > 0 else None,
            ))
        # O que tem plano ou movimento primeiro, do maior para o menor.
        itens.sort(key=lambda i: (
            -(i.planejado is not None or i.projetado > 0 or i.ano_anterior > 0),
            -(i.planejado or i.projetado or i.ano_anterior),
            i.nome,
        ))
        return PlanoDaContaRead(
            conta_id=conta_id, ano=ano, pode_editar=self._pode_editar(conta_id, usuario_id), itens=itens
        )

    def definir(self, conta_id: UUID, categoria_id: UUID, ano: int, valor: Decimal, usuario_id: UUID) -> None:
        self._exigir_edicao(conta_id, usuario_id)
        categoria = self.session.get(CategoriaORM, categoria_id)
        if categoria is None or categoria.conta_id not in (None, conta_id):
            raise NaoEncontradoError("Categoria não encontrada")
        plano = self.session.scalars(
            select(PlanoORM).where(
                PlanoORM.conta_id == conta_id, PlanoORM.categoria_id == categoria_id, PlanoORM.ano == ano
            )
        ).first()
        if plano is None:
            plano = PlanoORM(conta_id=conta_id, categoria_id=categoria_id, ano=ano)
            self.session.add(plano)
        if plano.valor != valor:
            plano.aviso = ""
        plano.valor = valor
        plano.definido_por = usuario_id
        plano.atualizado_em = agora()
        self.session.commit()

    def remover(self, conta_id: UUID, categoria_id: UUID, ano: int, usuario_id: UUID) -> None:
        self._exigir_edicao(conta_id, usuario_id)
        plano = self.session.scalars(
            select(PlanoORM).where(
                PlanoORM.conta_id == conta_id, PlanoORM.categoria_id == categoria_id, PlanoORM.ano == ano
            )
        ).first()
        if plano is not None:
            self.session.delete(plano)
            self.session.commit()


def _moeda(valor: Decimal) -> str:
    inteiro, centavos = f"{valor:,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def verificar_ritmo(session: Session, hoje: date | None = None) -> int:
    """Avisa (uma vez por nível) os limites de gasto do ano corrente que o
    ritmo vai passar, ou que já passaram. Devolve quantos avisos deu."""
    hoje = hoje or _hoje()
    planos = session.scalars(
        select(PlanoORM).where(PlanoORM.ano == hoje.year, PlanoORM.aviso != "estourou")
    ).all()
    avisos = 0
    por_conta: dict[UUID, list[PlanoORM]] = defaultdict(list)
    for plano in planos:
        por_conta[plano.conta_id].append(plano)
    for conta_id, da_conta in por_conta.items():
        movimento = movimento_por_categoria(session, [conta_id], hoje.year)
        conta = session.get(ContaORM, conta_id)
        for plano in da_conta:
            categoria = session.get(CategoriaORM, plano.categoria_id)
            if _lado(categoria, movimento, conta_id) != SAIDA:
                continue  # meta de entrada não "estoura"
            serie = movimento.get((conta_id, categoria.id, False), {})
            realizado = sum(serie.get(hoje.year, {}).values(), ZERO)
            _, projetado = projetar(hoje.year, hoje, serie.get(hoje.year, {}), serie.get(hoje.year - 1, {}))
            if realizado > plano.valor:
                nivel = "estourou"
                titulo = f"{categoria.nome} passou do plano de {hoje.year}"
                texto = f"Já foram {_moeda(realizado)} de {_moeda(plano.valor)} planejados em {conta.nome}."
            elif projetado > plano.valor and meses_vividos(hoje.year, hoje) >= MESES_PARA_AVISAR_RITMO and plano.aviso == "":
                nivel = "ritmo"
                titulo = f"{categoria.nome} vai passar do plano de {hoje.year}"
                texto = (f"No ritmo atual, fecha o ano em {_moeda(projetado.quantize(Decimal('0.01')))} "
                         f"de {_moeda(plano.valor)} planejados em {conta.nome}. Ainda dá tempo de ajustar.")
            else:
                continue
            plano.aviso = nivel
            session.commit()
            membros = session.scalars(select(MembroORM.membro).where(MembroORM.conta == conta_id)).all()
            notificacoes.notificar(session, membros, f"plano_{nivel}", titulo, texto, "/painel", conta_id)
            avisos += 1
    return avisos
