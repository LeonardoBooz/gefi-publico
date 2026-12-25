"""O fechamento do mês: um roteiro curto para revisar o mês que acabou.

Cada passo diz o que falta e leva aonde se resolve: categorizar o que
chegou sem categoria, informar o saldo dos depósitos, acertar a
contribuição dos caixas, olhar o plano do ano. Depois o resumo (o mês
contra o anterior e as categorias contra a média) e uma nota do que fica.

Fechar só marca o mês e guarda a nota; os números saem sempre dos
lançamentos, então mexer num lançamento depois não deixa nada desatualizado.
No começo do mês o sino lembra de fechar o anterior (`lembrar`).
"""

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.orm.models import TIPO_CONTA_PESSOAL
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Deposito as DepositoORM
from src.orm.models import FechamentoMes as FechamentoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import MOVIMENTO_ATUALIZACAO
from src.orm.models import MovimentoDeposito as MovimentoORM
from src.orm.models import Notificacao as NotificacaoORM
from src.orm.models import PlanoCategoria as PlanoORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import Usuario as UsuarioORM
from src.painel.esquemas import ContaDoPainel
from src.painel.fechamento_esquemas import (
    CategoriaDoMes,
    FechamentoCreate,
    FechamentoRead,
    MesFechado,
    PassoDoFechamento,
)
from src.painel.ritmo import ZERO
from src.service.autorizacao import pode_lancar
from src.service.contribuicoes import ServiceContribuicoes
from src.service.erros import ConflitoError
from src.service.notificacoes import notificar
from src.service.painel import FUSO, ServicePainel, _arredondar, _chave

MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro")
CATEGORIAS_NO_FECHAMENTO = 8
# Até que dia do mês seguinte o sino lembra de fechar o anterior.
DIAS_DO_LEMBRETE = 7
TIPO_LEMBRETE = "fechamento"


def nome_do_mes(mes: date) -> str:
    return MESES[mes.month - 1]


def _primeiro(dia: date) -> date:
    return dia.replace(day=1)


def _somar_meses(mes: date, n: int) -> date:
    total = mes.year * 12 + mes.month - 1 + n
    return date(total // 12, total % 12 + 1, 1)


def _instante(mes: date) -> datetime:
    return datetime(mes.year, mes.month, 1, tzinfo=FUSO)


def link_do_mes(mes: date) -> str:
    return f"/fechamento?mes={mes:%Y-%m}"


class ServiceFechamento:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- leitura ---------------------------------------------------------

    def do_mes(self, usuario: UsuarioORM, mes: date, conta_ids: list[UUID] | None,
               hoje: date | None = None) -> FechamentoRead:
        hoje = hoje or datetime.now(FUSO).date()
        mes = _primeiro(mes)
        disponiveis, escolhidas = ServicePainel(self.session).escolher(usuario.id, conta_ids)
        contas = [c for c in disponiveis if c.id in set(escolhidas)]

        lancamentos = self._lancamentos(escolhidas, _somar_meses(mes, -3), _somar_meses(mes, 1))
        do_mes = [l for l in lancamentos if l["mes"] == mes]
        anterior = [l for l in lancamentos if l["mes"] == _somar_meses(mes, -1)]
        entradas = sum((l["valor"] for l in do_mes if l["credito"]), ZERO)
        saidas = sum((l["valor"] for l in do_mes if not l["credito"]), ZERO)
        resultado_anterior = sum((l["valor"] if l["credito"] else -l["valor"] for l in anterior), ZERO)

        fechado = self._fechado(usuario.id, mes)
        return FechamentoRead(
            mes=mes,
            contas=[ContaDoPainel(id=c.id, nome=c.nome, tipo=c.tipo) for c in disponiveis],
            escolhidas=escolhidas,
            entradas=_arredondar(entradas),
            saidas=_arredondar(saidas),
            resultado=_arredondar(entradas - saidas),
            resultado_anterior=_arredondar(resultado_anterior),
            lancamentos=len(do_mes),
            passos=self._passos(usuario, contas, mes, hoje),
            categorias=self._categorias(lancamentos, mes),
            pode_fechar=mes <= _primeiro(hoje),
            fechado=MesFechado(mes=mes, nota=fechado.nota, fechado_em=fechado.fechado_em) if fechado else None,
            fechados_no_ano=list(self.session.scalars(
                select(FechamentoORM.competencia)
                .where(FechamentoORM.usuario_id == usuario.id,
                       FechamentoORM.competencia >= date(mes.year, 1, 1),
                       FechamentoORM.competencia <= date(mes.year, 12, 1))
                .order_by(FechamentoORM.competencia)
            )),
        )

    def _lancamentos(self, conta_ids: list[UUID], de: date, ate: date) -> list[dict]:
        if not conta_ids:
            return []
        local = func.timezone("America/Sao_Paulo", TransacaoORM.data_efetivacao)
        # Um lançamento ligado a duas contas do filtro conta uma vez só.
        ids = (
            select(TransaoContaORM.transacao_id)
            .where(TransaoContaORM.conta_id.in_(conta_ids))
            .distinct()
            .scalar_subquery()
        )
        linhas = self.session.execute(
            select(local, FinanceiraORM.valor, FinanceiraORM.credito, CategoriaORM.nome, CategoriaORM.icone)
            .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
            .outerjoin(CategoriaORM, CategoriaORM.id == TransacaoORM.categoria_id)
            .where(TransacaoORM.id.in_(ids),
                   TransacaoORM.data_efetivacao >= _instante(de),
                   TransacaoORM.data_efetivacao < _instante(ate))
        ).all()
        return [
            {"mes": _primeiro(quando.date()), "valor": Decimal(v), "credito": c, "categoria": nome, "icone": icone}
            for quando, v, c, nome, icone in linhas
        ]

    def _categorias(self, lancamentos: list[dict], mes: date) -> list[CategoriaDoMes]:
        no_mes: dict[str, dict] = {}
        antes: dict[str, Decimal] = defaultdict(lambda: ZERO)
        for l in lancamentos:
            if l["credito"] or not l["categoria"]:
                continue
            chave = _chave(l["categoria"])
            if l["mes"] == mes:
                item = no_mes.setdefault(chave, {"nome": l["categoria"], "icone": l["icone"] or "etiqueta", "total": ZERO})
                item["total"] += l["valor"]
            else:
                antes[chave] += l["valor"]
        itens = []
        for chave, item in no_mes.items():
            media = antes[chave] / 3
            itens.append(CategoriaDoMes(
                nome=item["nome"], icone=item["icone"], total=_arredondar(item["total"]),
                media=_arredondar(media), variacao=_arredondar(item["total"] - media),
            ))
        itens.sort(key=lambda c: c.total, reverse=True)
        return itens[:CATEGORIAS_NO_FECHAMENTO]

    # --- os passos -------------------------------------------------------

    def _passos(self, usuario: UsuarioORM, contas: list[ContaORM], mes: date, hoje: date) -> list[PassoDoFechamento]:
        passos = [self._categorizar(usuario, contas, mes)]
        depositos = self._depositos(contas, mes)
        if depositos:
            passos.append(depositos)
        contribuicoes = self._contribuicoes(usuario, contas, mes, hoje)
        if contribuicoes:
            passos.append(contribuicoes)
        plano = self._plano(contas, mes)
        if plano:
            passos.append(plano)
        return passos

    def _categorizar(self, usuario: UsuarioORM, contas: list[ContaORM], mes: date) -> PassoDoFechamento:
        if not contas:
            por_conta = []
        else:
            por_conta = self.session.execute(
                select(TransaoContaORM.conta_id, func.count(func.distinct(TransacaoORM.id)))
                .join(TransacaoORM, TransacaoORM.id == TransaoContaORM.transacao_id)
                .where(TransaoContaORM.conta_id.in_([c.id for c in contas]),
                       TransacaoORM.categoria_id.is_(None),
                       TransacaoORM.data_efetivacao >= _instante(mes),
                       TransacaoORM.data_efetivacao < _instante(_somar_meses(mes, 1)))
                .group_by(TransaoContaORM.conta_id)
            ).all()
        # Só leva aonde a pessoa pode categorizar; o resto ela não resolve.
        membros = {m.conta: m for m in self.session.scalars(
            select(MembroORM).where(MembroORM.membro == usuario.id))}
        resolviveis = sorted(
            ((n, cid) for cid, n in por_conta
             if cid in membros and pode_lancar(self.session.get(ContaORM, cid), membros[cid])),
            reverse=True,
        )
        total = sum(n for n, _ in resolviveis)
        if total == 0:
            return PassoDoFechamento(
                chave="categorizar", titulo="Tudo categorizado", estado="feito",
                texto=f"Os lançamentos de {nome_do_mes(mes)} já têm categoria.",
            )
        return PassoDoFechamento(
            chave="categorizar", estado="pendente", pendentes=total,
            titulo=f"{total} {'lançamento' if total == 1 else 'lançamentos'} sem categoria",
            texto="Sem categoria, o gasto não entra no plano nem no resumo por categoria.",
            link=f"/categorizar?conta={resolviveis[0][1]}", acao="Categorizar",
        )

    def _depositos(self, contas: list[ContaORM], mes: date) -> PassoDoFechamento | None:
        abertos = list(self.session.scalars(
            select(DepositoORM).where(
                DepositoORM.conta_id.in_([c.id for c in contas]),
                DepositoORM.encerrado_em.is_(None),
                DepositoORM.criado_em < _instante(_somar_meses(mes, 1)),
            )
        )) if contas else []
        if not abertos:
            return None
        # Saldo informado durante o mês ou logo depois (o extrato do mês chega no seguinte).
        atualizados = set(self.session.scalars(
            select(MovimentoORM.deposito_id).where(
                MovimentoORM.deposito_id.in_([d.id for d in abertos]),
                MovimentoORM.tipo == MOVIMENTO_ATUALIZACAO,
                MovimentoORM.data >= _instante(mes),
                MovimentoORM.data < _instante(_somar_meses(mes, 1)) + timedelta(days=DIAS_DO_LEMBRETE),
            )
        ))
        faltam = [d for d in abertos if d.id not in atualizados]
        if not faltam:
            return PassoDoFechamento(
                chave="depositos", titulo="Depósitos em dia", estado="feito",
                texto="O saldo de todos os depósitos foi informado, e o rendimento do mês aparece no painel.",
            )
        nomes = ", ".join(d.nome for d in faltam[:3]) + ("…" if len(faltam) > 3 else "")
        return PassoDoFechamento(
            chave="depositos", estado="pendente", pendentes=len(faltam),
            titulo=f"Informe o saldo de {len(faltam)} {'depósito' if len(faltam) == 1 else 'depósitos'}",
            texto=f"Com o saldo do banco ({nomes}), o Gefi calcula quanto rendeu no mês.",
            link="/depositos", acao="Informar saldo",
        )

    def _contribuicoes(self, usuario: UsuarioORM, contas: list[ContaORM], mes: date, hoje: date) -> PassoDoFechamento | None:
        servico = ServiceContribuicoes(self.session)
        devidas = []
        for conta in contas:
            if conta.tipo == TIPO_CONTA_PESSOAL or conta.contribuicao_valor is None:
                continue
            for c in servico.minhas(conta.id, usuario.id):
                if c.competencia == mes:
                    devidas.append((conta, c))
        if not devidas:
            return None
        abertas = [(conta, c) for conta, c in devidas if c.situacao not in ("em_dia", "aguardando")]
        if not abertas:
            return PassoDoFechamento(
                chave="contribuicoes", titulo="Contribuições pagas", estado="feito",
                texto=f"Sua parte nos caixas em {nome_do_mes(mes)} está paga ou aguardando a conferência.",
            )
        conta, _ = abertas[0]
        falta = sum((c.falta for _, c in abertas), ZERO)
        return PassoDoFechamento(
            chave="contribuicoes", estado="pendente", pendentes=len(abertas),
            titulo=f"Contribuição em aberto em {len(abertas)} {'caixa' if len(abertas) == 1 else 'caixas'}",
            texto=f"Faltam R$ {_arredondar(falta):.2f}".replace(".", ",") + f" ({', '.join(c.nome for c, _ in abertas)}).",
            link=f"/contas/{conta.id}", acao="Ver contribuição",
        )

    def _plano(self, contas: list[ContaORM], mes: date) -> PassoDoFechamento | None:
        planos = list(self.session.scalars(
            select(PlanoORM).where(PlanoORM.conta_id.in_([c.id for c in contas]), PlanoORM.ano == mes.year)
        )) if contas else []
        if not planos:
            return None
        alerta = [p for p in planos if p.aviso]
        if not alerta:
            return PassoDoFechamento(
                chave="plano", titulo="Plano do ano no ritmo", estado="feito",
                texto=f"Nenhuma das {len(planos)} categorias planejadas vai passar do limite de {mes.year}.",
                link=f"/planejar?ano={mes.year}", acao="Ver plano",
            )
        estouradas = sum(1 for p in alerta if p.aviso == "estourou")
        return PassoDoFechamento(
            chave="plano", estado="atencao", pendentes=len(alerta),
            titulo=f"{len(alerta)} {'categoria fora' if len(alerta) == 1 else 'categorias fora'} do plano",
            texto=(f"{estouradas} já passou do limite do ano; " if estouradas else "")
            + "vale ajustar o plano ou o ritmo antes do próximo mês.",
            link=f"/planejar?ano={mes.year}", acao="Rever o plano",
        )

    # --- fechar ----------------------------------------------------------

    def _fechado(self, usuario_id: UUID, mes: date) -> FechamentoORM | None:
        return self.session.scalars(
            select(FechamentoORM).where(FechamentoORM.usuario_id == usuario_id, FechamentoORM.competencia == mes)
        ).first()

    def fechar(self, usuario: UsuarioORM, mes: date, dados: FechamentoCreate, hoje: date | None = None) -> MesFechado:
        hoje = hoje or datetime.now(FUSO).date()
        mes = _primeiro(mes)
        if mes > _primeiro(hoje):
            raise ConflitoError("Esse mês ainda não começou.")
        registro = self._fechado(usuario.id, mes)
        if registro is None:
            registro = FechamentoORM(usuario_id=usuario.id, competencia=mes)
            self.session.add(registro)
        registro.nota = dados.nota
        self.session.commit()
        self.session.refresh(registro)
        # O lembrete deste mês, se ainda estiver no sino, já cumpriu o papel.
        self.session.query(NotificacaoORM).filter(
            NotificacaoORM.usuario_id == usuario.id,
            NotificacaoORM.tipo == TIPO_LEMBRETE,
            NotificacaoORM.link == link_do_mes(mes),
            NotificacaoORM.lida_em.is_(None),
        ).update({NotificacaoORM.lida_em: registro.fechado_em}, synchronize_session=False)
        self.session.commit()
        return MesFechado(mes=mes, nota=registro.nota, fechado_em=registro.fechado_em)

    def reabrir(self, usuario: UsuarioORM, mes: date) -> None:
        registro = self._fechado(usuario.id, _primeiro(mes))
        if registro is not None:
            self.session.delete(registro)
            self.session.commit()


def lembrar(session: Session, hoje: date | None = None) -> int:
    """Nos primeiros dias do mês, lembra (uma vez) quem teve lançamento no
    mês anterior e ainda não o fechou. Devolve quantos lembrou."""
    hoje = hoje or datetime.now(FUSO).date()
    if hoje.day > DIAS_DO_LEMBRETE:
        return 0
    mes = _somar_meses(_primeiro(hoje), -1)
    link = link_do_mes(mes)
    com_movimento = (
        select(MembroORM.membro)
        .join(TransaoContaORM, TransaoContaORM.conta_id == MembroORM.conta)
        .join(TransacaoORM, TransacaoORM.id == TransaoContaORM.transacao_id)
        .where(TransacaoORM.data_efetivacao >= _instante(mes),
               TransacaoORM.data_efetivacao < _instante(_somar_meses(mes, 1)))
        .distinct()
    )
    ja_fechou = select(FechamentoORM.usuario_id).where(FechamentoORM.competencia == mes)
    ja_lembrado = select(NotificacaoORM.usuario_id).where(
        NotificacaoORM.tipo == TIPO_LEMBRETE, NotificacaoORM.link == link)
    alvo = set(session.scalars(
        select(UsuarioORM.id).where(
            UsuarioORM.id.in_(com_movimento),
            UsuarioORM.id.not_in(ja_fechou),
            UsuarioORM.id.not_in(ja_lembrado),
            UsuarioORM.conta_excluida.is_(False),
            UsuarioORM.exemplo_expira_em.is_(None),
        )
    ))
    if not alvo:
        return 0
    notificar(
        session, alvo, TIPO_LEMBRETE,
        f"Hora de fechar {nome_do_mes(mes)}",
        "Uns minutos para categorizar o que faltou, conferir os depósitos e ver como o mês fechou.",
        link,
    )
    return len(alvo)
