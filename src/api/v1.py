"""API para empresas, versão 1. Ver src/api/__init__.py e docs/entidades.md."""

import datetime
from uuid import UUID

from fastapi import APIRouter, Header, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from src.api.autenticacao import Chamador, ChamadorDep
from src.api.esquemas import CaixaApi, CategoriaResumo, LancamentoApi, LancamentoEnvio, ResumoApi
from src.orm.deps import SessionDep
from src.orm.models import ORIGEM_API
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import EnvioApi as EnvioORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransacaoContaORM
from src.orm.models import Usuario as UsuarioORM
from src.service.contas import ServiceContas
from src.service.erros import ConflitoError, NaoEncontradoError
from src.service.transacoes import ServiceTransacoes
from src.transacao.filtros import FiltroTransacoes
from src.transacao.transacao import TransacaoCreate, TransacaoRead

router = APIRouter(prefix="/v1", tags=["API para empresas"])


def _caixa(session, chamador: Chamador, caixa_id: UUID) -> ContaORM:
    """Só os caixas da entidade da chave. Os outros nem existem para ela."""
    conta = session.get(ContaORM, caixa_id)
    if conta is None or conta.entidade_id != chamador.entidade.id:
        raise NaoEncontradoError("Caixa não encontrado")
    return conta


def _lancamento(t: TransacaoRead) -> LancamentoApi:
    return LancamentoApi(id=t.id, caixa_id=t.conta_id, descricao=t.descricao, data=t.data_efetivacao,
                         valor=t.valor, entrada=t.credito, categoria=t.categoria_nome, origem=t.origem)


@router.get("/caixas")
def caixas(session: SessionDep, chamador: ChamadorDep) -> list[CaixaApi]:
    """Os caixas da empresa, com saldo."""
    chamador.exigir("leitura")
    contas = session.scalars(select(ContaORM).where(ContaORM.entidade_id == chamador.entidade.id)
                             .order_by(ContaORM.nome)).all()
    ids = [c.id for c in contas]
    saldos = ServiceContas(session)._saldos(ids)
    pessoas = dict(session.execute(select(MembroORM.conta, func.count()).where(MembroORM.conta.in_(ids))
                                   .group_by(MembroORM.conta)).all())
    return [CaixaApi(id=c.id, nome=c.nome, saldo=saldos.get(c.id, 0), pessoas=pessoas.get(c.id, 0)) for c in contas]


@router.get("/caixas/{caixa_id}/lancamentos")
def lancamentos(
    caixa_id: UUID,
    session: SessionDep,
    chamador: ChamadorDep,
    desde: datetime.date | None = None,
    ate: datetime.date | None = None,
    limite: int = Query(100, ge=1, le=500),
    deslocamento: int = Query(0, ge=0),
) -> list[LancamentoApi]:
    """Lançamentos do caixa, mais recentes primeiro."""
    chamador.exigir("leitura")
    _caixa(session, chamador, caixa_id)
    filtro = FiltroTransacoes(conta_id=caixa_id, desde=desde, ate=ate)
    return [_lancamento(t) for t in ServiceTransacoes(session).listar(
        filtro=filtro, limite=limite, deslocamento=deslocamento)]


@router.get("/caixas/{caixa_id}/resumo")
def resumo(
    caixa_id: UUID,
    session: SessionDep,
    chamador: ChamadorDep,
    desde: datetime.date | None = None,
    ate: datetime.date | None = None,
) -> ResumoApi:
    """Entradas, saídas e saídas por categoria no período."""
    chamador.exigir("leitura")
    _caixa(session, chamador, caixa_id)
    filtro = FiltroTransacoes(conta_id=caixa_id, desde=desde, ate=ate)
    total = ServiceTransacoes(session).resumir(filtro)
    consulta = (
        select(CategoriaORM.nome, func.sum(FinanceiraORM.valor))
        .select_from(TransacaoORM)
        .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
        .join(TransacaoContaORM, TransacaoContaORM.transacao_id == TransacaoORM.id)
        .outerjoin(CategoriaORM, CategoriaORM.id == TransacaoORM.categoria_id)
        .where(TransacaoContaORM.conta_id == caixa_id, FinanceiraORM.credito.is_(False))
        .group_by(CategoriaORM.nome)
        .order_by(func.sum(FinanceiraORM.valor).desc())
    )
    if desde:
        consulta = consulta.where(func.date(TransacaoORM.data_efetivacao) >= desde)
    if ate:
        consulta = consulta.where(func.date(TransacaoORM.data_efetivacao) <= ate)
    return ResumoApi(caixa_id=caixa_id, desde=desde, ate=ate, entradas=total.entradas, saidas=total.saidas,
                     saldo=total.saldo, saidas_por_categoria=[
                         CategoriaResumo(categoria=nome, total=valor) for nome, valor in session.execute(consulta)])


@router.post("/caixas/{caixa_id}/lancamentos", status_code=201)
def enviar(
    caixa_id: UUID,
    dados: LancamentoEnvio,
    resposta: Response,
    session: SessionDep,
    chamador: ChamadorDep,
    idempotencia: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
) -> LancamentoApi:
    """Envia um lançamento de outro sistema (ERP, cartão corporativo).

    `Idempotency-Key` é obrigatório: reenviar com a mesma chave devolve o
    lançamento já criado (200), sem duplicar.
    """
    chamador.exigir("lancamentos")
    _caixa(session, chamador, caixa_id)
    entidade_id = chamador.entidade.id
    anterior = session.scalars(select(EnvioORM).where(
        EnvioORM.entidade_id == entidade_id, EnvioORM.idempotencia == idempotencia)).first()
    if anterior is not None:
        return _ja_enviado(session, anterior, resposta)

    # Quem lança, no histórico do caixa, é quem criou a chave.
    autor = session.get(UsuarioORM, chamador.chave.criada_por) if chamador.chave.criada_por else None
    if autor is None or autor.conta_excluida:
        raise ConflitoError("Quem criou esta chave não está mais no Gefi: crie outra chave")
    categoria_id = None
    if dados.categoria:
        categoria_id = session.scalars(
            select(CategoriaORM.id).where(
                func.lower(CategoriaORM.nome) == dados.categoria.strip().lower(),
                or_(CategoriaORM.conta_id.is_(None), CategoriaORM.conta_id == caixa_id),
            ).order_by(CategoriaORM.conta_id.is_(None))
        ).first()
        if categoria_id is None:
            raise NaoEncontradoError(f"Categoria '{dados.categoria}' não existe neste caixa")

    # Reserva a chave de idempotência antes de lançar: dois envios iguais
    # ao mesmo tempo não viram dois lançamentos.
    envio = EnvioORM(entidade_id=entidade_id, idempotencia=idempotencia)
    session.add(envio)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        anterior = session.scalars(select(EnvioORM).where(
            EnvioORM.entidade_id == entidade_id, EnvioORM.idempotencia == idempotencia)).first()
        return _ja_enviado(session, anterior, resposta)
    try:
        criada = ServiceTransacoes(session).criar(TransacaoCreate(
            descricao=dados.descricao, conta_id=caixa_id, data_efetivacao=dados.data, valor=dados.valor,
            credito=dados.entrada, categoria_id=categoria_id), autor.id)
    except Exception:
        session.rollback()
        session.delete(session.get(EnvioORM, envio.id))
        session.commit()
        raise
    session.get(TransacaoORM, criada.id).origem = ORIGEM_API
    envio.transacao_id = criada.id
    session.commit()
    return _lancamento(criada.model_copy(update={"origem": ORIGEM_API}))


def _ja_enviado(session, envio: EnvioORM, resposta: Response) -> LancamentoApi:
    if envio.transacao_id is None:
        raise ConflitoError("Um envio com esta Idempotency-Key ainda está em andamento ou o lançamento foi apagado")
    transacao = ServiceTransacoes(session).buscar(envio.transacao_id)
    resposta.status_code = 200
    return _lancamento(transacao)
