"""O modo Categorizar: lançamentos sem categoria, um por vez, com sugestão.

Desenho: src/categorizacao/sugestao.py (de onde vem a sugestão) e
src/categorizacao/conquistas.py (o que se conquista).
"""

from collections import Counter, defaultdict
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from src.categorizacao import conquistas as regras_conquista
from src.categorizacao import sugestao
from src.categorizacao.esquemas import (
    AplicadaRead,
    CategorizarRead,
    ConquistaDeCategorizar,
    Pendente,
    Progresso,
    ResumoRead,
)
from src.orm.models import (
    CATEGORIA_AMBAS,
    CATEGORIA_CREDITO,
    CATEGORIA_DEBITO,
    ORIGEM_CONTRIBUICAO,
    ORIGEM_DEPOSITO,
    ORIGEM_REPASSE,
    agora,
)
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.service.transacoes import ServiceTransacoes
from src.transacao.transacao import TransacaoUpdate

LIMITE = 30
HISTORICO = 3000
# Dinheiro que só muda de lugar entre contas do Gefi.
_INTERNAS = frozenset({ORIGEM_CONTRIBUICAO, ORIGEM_REPASSE, ORIGEM_DEPOSITO})


def _serve(categoria: CategoriaORM, credito: bool) -> bool:
    lado = CATEGORIA_CREDITO if credito else CATEGORIA_DEBITO
    return categoria.aplica_a in (lado, CATEGORIA_AMBAS)


class ServiceCategorizar:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _da_conta(self, conta_id: UUID):
        return (
            select(TransacaoORM, FinanceiraORM)
            .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
            .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
            .where(TransaoContaORM.conta_id == conta_id)
        )

    def _categorias(self, conta_id: UUID) -> dict[UUID, CategoriaORM]:
        return {
            c.id: c
            for c in self.session.scalars(
                select(CategoriaORM).where(
                    (CategoriaORM.conta_id == conta_id) | CategoriaORM.conta_id.is_(None)
                )
            )
        }

    def pendentes(self, conta_id: UUID) -> CategorizarRead:
        categorias = self._categorias(conta_id)
        # Própria da conta vence a predefinida de mesmo nome.
        por_nome: dict[str, CategoriaORM] = {}
        for c in sorted(categorias.values(), key=lambda c: c.conta_id is not None):
            por_nome[c.nome] = c

        historico: dict[str, Counter] = defaultdict(Counter)
        for descricao, categoria_id in self.session.execute(
            select(TransacaoORM.descricao, TransacaoORM.categoria_id)
            .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
            .where(TransaoContaORM.conta_id == conta_id, TransacaoORM.categoria_id.is_not(None))
            .order_by(TransacaoORM.data_efetivacao.desc())
            .limit(HISTORICO)
        ):
            historico[sugestao.normalizar(descricao)][categoria_id] += 1

        linhas = self.session.execute(
            self._da_conta(conta_id)
            .where(TransacaoORM.categoria_id.is_(None))
            .order_by(TransacaoORM.data_efetivacao.desc(), TransacaoORM.id)
            .limit(LIMITE)
        ).all()
        pendentes = []
        for transacao, financeira in linhas:
            sugerida, motivo = self._sugerir(
                transacao, financeira.credito, historico, categorias, por_nome
            )
            pendentes.append(
                Pendente(
                    transacao_id=transacao.id,
                    descricao=transacao.descricao,
                    data=transacao.data_efetivacao,
                    valor=financeira.valor,
                    credito=financeira.credito,
                    sugestao_id=sugerida.id if sugerida else None,
                    sugestao_motivo=motivo,
                )
            )
        return CategorizarRead(pendentes=pendentes, progresso=self.progresso(conta_id))

    @staticmethod
    def _sugerir(transacao, credito, historico, categorias, por_nome):
        contagem = Counter(
            {
                cid: n
                for cid, n in historico.get(sugestao.normalizar(transacao.descricao), Counter()).items()
                if cid in categorias and _serve(categorias[cid], credito)
            }
        )
        if contagem:
            return categorias[sugestao.mais_usada(contagem)], "historico"
        nome = "Transferência" if transacao.origem in _INTERNAS else sugestao.por_palavra(transacao.descricao)
        candidata = por_nome.get(nome) if nome else None
        if candidata is not None and _serve(candidata, credito):
            return candidata, "palavra"
        return None, None

    def progresso(self, conta_id: UUID, hoje: date | None = None) -> Progresso:
        hoje = hoje or agora().date()
        inicio = hoje.replace(day=1)
        fim = date(inicio.year + inicio.month // 12, inicio.month % 12 + 1, 1)
        base = (
            select(func.count(), func.count(TransacaoORM.categoria_id))
            .select_from(TransacaoORM)
            .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
            .where(TransaoContaORM.conta_id == conta_id)
        )
        total, categorizados = self.session.execute(
            base.where(TransacaoORM.data_efetivacao >= inicio, TransacaoORM.data_efetivacao < fim)
        ).one()
        todos, com = self.session.execute(base).one()
        return Progresso(mes=inicio, total=total, categorizados=categorizados, pendentes=todos - com)

    def aplicar(
        self, conta_id: UUID, transacao_id: UUID, categoria_id: UUID, usuario_id: UUID
    ) -> AplicadaRead:
        antes = {c.id for c in self.resumo(usuario_id).conquistas if c.conquistada}
        ServiceTransacoes(self.session).atualizar(
            transacao_id, TransacaoUpdate(categoria_id=categoria_id), usuario_id
        )
        novas = [c for c in self.resumo(usuario_id).conquistas if c.conquistada and c.id not in antes]
        return AplicadaRead(progresso=self.progresso(conta_id), conquistas_novas=novas)

    def resumo(self, usuario_id: UUID, hoje: date | None = None) -> ResumoRead:
        hoje = hoje or agora().date()
        total, distintas = self.session.execute(
            select(func.count(), func.count(func.distinct(TransacaoORM.categoria_id))).where(
                TransacaoORM.categorizada_por == usuario_id
            )
        ).one()
        dias = list(
            self.session.scalars(
                select(TransacaoORM.categorizada_em).where(
                    TransacaoORM.categorizada_por == usuario_id,
                    TransacaoORM.categorizada_em >= agora() - timedelta(weeks=60),
                )
            )
        )
        lista = regras_conquista.calcular(
            total, dias, distintas, self._mes_impecavel(usuario_id) if total else False, hoje
        )
        return ResumoRead(
            total=total,
            semanas_seguidas=regras_conquista.semanas_seguidas(dias, hoje),
            conquistas=[ConquistaDeCategorizar(**c.__dict__) for c in lista],
        )

    def _mes_impecavel(self, usuario_id: UUID) -> bool:
        """Algum mês, numa conta da pessoa, com tudo categorizado e por ela também."""
        mes = func.date_trunc("month", TransacaoORM.data_efetivacao)
        consulta = (
            select(TransaoContaORM.conta_id, mes)
            .select_from(TransacaoORM)
            .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
            .join(
                MembroORM,
                and_(MembroORM.conta == TransaoContaORM.conta_id, MembroORM.membro == usuario_id),
            )
            .group_by(TransaoContaORM.conta_id, mes)
            .having(
                func.count() >= regras_conquista.MINIMO_DO_MES,
                func.count(TransacaoORM.categoria_id) == func.count(),
                func.count().filter(TransacaoORM.categorizada_por == usuario_id) > 0,
            )
            .limit(1)
        )
        return self.session.execute(consulta).first() is not None
