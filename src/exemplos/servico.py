"""Monta um exemplo interativo, abre a sessão nele e apaga os vencidos.

Cada clique num exemplo da página inicial cria, só para aquele visitante,
pessoas fictícias e caixas com lançamentos, projetos, contribuições e
decisões, plano do ano, depósitos, alertas e conversas, usando os MESMOS
serviços do app. Por isso tudo funciona: lançar, reservar, votar,
comentar, fechar o mês, conversar com o Gefi. O que não acontece é efeito fora
do exemplo: ninguém recebe e-mail, ninguém de verdade é convidado, e
tudo é apagado quando o prazo passa (ou quando a pessoa sai).
"""

import logging
import secrets
import unicodedata
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src import config
from src.autenticacao.sessao import OrigemSessao, SessaoEmitida
from src.contas.conta import ContaCreate, ContaUpdate
from src.contas.contribuicoes import PagamentoConfirmar, PagamentoCreate
from src.contas.membros import MembroCreate
from src.decisao.decisao import DecisaoCreate, OpcaoCreate, VotoCreate
from src.decisao.projeto import ProjetoCreate
from src.alertas.esquemas import AlertaCreate
from src.comentarios.esquemas import ComentarioCreate
from src.depositos.esquemas import DepositoCreate, MovimentoCreate
from src.exemplos.cenarios import (
    CENARIOS,
    AlertaEx,
    CaixaEx,
    Cenario,
    ComentarioEx,
    DepositoEx,
    Lanc,
    ProjetoEx,
)
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Contribuicao as ContribuicaoORM
from src.orm.models import FechamentoMes as FechamentoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import PlanoCategoria as PlanoORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import agora
from src.service import conta_pessoal, contribuicoes, expurgo
from src.service.alertas import ServiceAlertas
from src.service.comentarios import ServiceComentarios
from src.service.contas import ServiceContas
from src.service.depositos import ServiceDepositos
from src.service.decisoes import ServiceDecisoes
from src.service.erros import NaoEncontradoError, ProibidoError
from src.service.painel import FUSO
from src.service.projetos import ServiceProjetos
from src.service.sessoes import ServiceSessoes
from src.service.transacoes import ServiceTransacoes
from src.transacao.transacao import TransacaoCreate

logger = logging.getLogger("gefi.exemplos")

# Domínio reservado (RFC 2606): nunca entrega e-mail para ninguém.
DOMINIO = "exemplo.invalid"


def eh_do_exemplo(email: str) -> bool:
    return email.lower().endswith("@" + DOMINIO)


def recusar_no_exemplo(usuario: UsuarioORM, acao: str) -> None:
    """Para o que teria efeito fora do exemplo (e-mail, convite, arquivos)."""
    if usuario.em_exemplo:
        raise ProibidoError(
            f"No exemplo não dá para {acao}. Crie sua conta para usar isso de verdade."
        )


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if c.isascii() and c.isalnum())


# --------------------------------------------------------------- datas --


def _dia(quando, hoje: date) -> datetime:
    if isinstance(quando, int):
        dia = hoje - timedelta(days=quando)
    else:
        _, meses, numero = quando
        ano, mes = divmod(hoje.month - 1 + meses, 12)
        primeiro = date(hoje.year + ano, mes + 1, 1)
        seguinte = (primeiro + timedelta(days=32)).replace(day=1)
        ultimo = (seguinte - timedelta(days=1)).day
        teto = hoje.day if meses == 0 else ultimo
        dia = primeiro.replace(day=min(numero, teto))
    return datetime.combine(dia, time(12), tzinfo=contribuicoes.FUSO)


# ---------------------------------------------------------- montagem --


class MontagemExemplo:
    def __init__(self, session: Session, cenario: Cenario, expira_em: datetime) -> None:
        self.session = session
        self.cenario = cenario
        self.expira_em = expira_em
        self.hoje = contribuicoes.hoje()
        self.pessoas: list[UsuarioORM] = []

    def montar(self) -> tuple[UsuarioORM, str]:
        self._criar_pessoas()
        voce = self.pessoas[0]
        pessoal = conta_pessoal.garantir(self.session, voce.id)
        self._lancar(pessoal, self.cenario.pessoal)
        self._projetos(pessoal, self.cenario.projetos_pessoais)
        self._plano(pessoal, self.cenario.plano_pessoal)
        self._depositos(pessoal, self.cenario.depositos)
        self._alertas(pessoal, self.cenario.alertas_pessoais)
        self._fechados(voce)

        caixas = [self._caixa(c) for c in self.cenario.caixas]
        destino = self.cenario.destino
        link = "/minhas-financas" if destino == "pessoal" else f"/contas/{caixas[destino].id}"
        self.session.commit()
        return voce, link

    def _criar_pessoas(self) -> None:
        marca = secrets.token_hex(4)
        for posicao, (nome, sobrenome) in enumerate(self.cenario.pessoas):
            pessoa = UsuarioORM(
                nome=nome,
                ultimo_nome=sobrenome,
                email=f"{marca}-{posicao}@{DOMINIO}",
                # Legível na lista de membros e único: "julia.3fa9c1d0".
                apelido=f"{_sem_acento(nome).lower()[:10]}.{marca}",
                senha=None,
                email_verificado=True,
                pesquisavel=False,
                exemplo_expira_em=self.expira_em,
            )
            self.session.add(pessoa)
            self.pessoas.append(pessoa)
        self.session.flush()
        for pessoa in self.pessoas[1:]:
            conta_pessoal.garantir(self.session, pessoa.id)

    def _caixa(self, modelo: CaixaEx) -> ContaORM:
        servico = ServiceContas(self.session)
        criada = servico.criar(
            ContaCreate(nome=modelo.nome, quem_lanca=modelo.quem_lanca),
            criador=self.pessoas[modelo.criador].id,
        )
        conta = self.session.get(ContaORM, criada.id)
        for posicao, papel in modelo.membros.items():
            servico.adicionar_membro(
                conta.id, MembroCreate(membro=self.pessoas[posicao].id, papel=papel)
            )
        if modelo.reserva_votacao_acima:
            servico.atualizar(
                conta.id, ContaUpdate(reserva_votacao_acima=Decimal(modelo.reserva_votacao_acima))
            )
        lancamentos = self._lancar(conta, modelo.lancamentos)
        if modelo.contribuicao:
            self._contribuicoes(conta, modelo)
        projetos = self._projetos(conta, modelo.projetos)
        decisoes = self._decisoes(conta, modelo)
        self._plano(conta, modelo.plano)
        self._alertas(conta, modelo.alertas)
        self._comentarios(modelo.comentarios, {"lancamento": lancamentos, "projeto": projetos, "decisao": decisoes})
        return conta

    def _vinculo(self, conta: ContaORM, posicao: int) -> MembroORM:
        return self.session.scalars(
            select(MembroORM).where(
                MembroORM.conta == conta.id, MembroORM.membro == self.pessoas[posicao].id
            )
        ).one()

    def _categoria(self, nome: str) -> UUID | None:
        if not nome:
            return None
        return self.session.scalars(
            select(CategoriaORM.id).where(CategoriaORM.conta_id.is_(None), CategoriaORM.nome == nome)
        ).first()

    def _lancar(self, conta: ContaORM, itens: tuple[Lanc, ...]) -> list[UUID]:
        servico = ServiceTransacoes(self.session)
        ids = []
        for item in itens:
            criada = servico.criar(
                TransacaoCreate(
                    descricao=item.descricao,
                    conta_id=conta.id,
                    data_efetivacao=_dia(item.quando, self.hoje),
                    valor=Decimal(item.valor),
                    credito=item.credito,
                    categoria_id=self._categoria(item.categoria),
                ),
                usuario_id=self.pessoas[item.quem].id,
            )
            ids.append(criada.id)
        return ids

    def _contribuicoes(self, conta: ContaORM, modelo: CaixaEx) -> None:
        valor, dia = modelo.contribuicao
        este_mes = contribuicoes.mes(self.hoje)
        mes_passado = contribuicoes.mes(este_mes - timedelta(days=1))
        ServiceContas(self.session).atualizar(
            conta.id,
            ContaUpdate(
                contribuicao_valor=Decimal(valor),
                contribuicao_dia=dia,
                contribuicao_inicio=mes_passado,
            ),
        )
        servico = contribuicoes.ServiceContribuicoes(self.session)
        servico.sincronizar(conta.id)
        tesouraria = next(
            self._vinculo(conta, p)
            for p in [modelo.criador, *modelo.membros]
            if p == modelo.criador or modelo.membros[p] == "tesoureiro"
        )
        # Quem confere é alguém da tesouraria que não seja o pagante,
        # para o exemplo não mostrar "autoconfirmado" sem motivo.
        tesoureiros = [modelo.criador] + [p for p, papel in modelo.membros.items() if papel != "membro"]

        def cobranca(posicao: int, competencia: date) -> ContribuicaoORM:
            return self.session.scalars(
                select(ContribuicaoORM).where(
                    ContribuicaoORM.conta_id == conta.id,
                    ContribuicaoORM.usuario_id == self.pessoas[posicao].id,
                    ContribuicaoORM.competencia == competencia,
                )
            ).one()

        participantes = [modelo.criador, *modelo.membros]
        for posicao in participantes:
            situacoes = [(mes_passado, "confirmado"), (este_mes, modelo.pagamentos.get(posicao))]
            for competencia, situacao in situacoes:
                if situacao is None:
                    continue
                pagamento = servico.pagar(
                    conta.id,
                    cobranca(posicao, competencia).id,
                    PagamentoCreate(valor=Decimal(valor)),
                    self._vinculo(conta, posicao),
                )
                if situacao == "confirmado":
                    conferente = next((p for p in tesoureiros if p != posicao), None)
                    quem = self._vinculo(conta, conferente) if conferente is not None else tesouraria
                    servico.confirmar(conta.id, pagamento.id, PagamentoConfirmar(), quem.membro)

    def _projetos(self, conta: ContaORM, projetos: tuple[ProjetoEx, ...]) -> list[UUID]:
        if not projetos:
            return []
        ids = []
        servico = ServiceProjetos(self.session)
        vinculo = self.session.scalars(
            select(MembroORM).where(MembroORM.conta == conta.id).order_by(MembroORM.papel)
        ).first()
        for modelo in projetos:
            projeto = servico.criar(
                conta.id,
                ProjetoCreate(
                    nome=modelo.nome,
                    descricao=modelo.descricao,
                    valor_alvo=Decimal(modelo.alvo) if modelo.alvo else None,
                ),
                vinculo.id,
            )
            ids.append(projeto.id)
            if Decimal(modelo.reservado) > 0:
                # Direto na tabela: o limite de votação do caixa transformaria
                # a reserva inicial do exemplo numa decisão pendente.
                self.session.add(
                    ReservaORM(
                        projeto_id=projeto.id,
                        valor=Decimal(modelo.reservado),
                        feita_por=vinculo.membro,
                        motivo="Reserva inicial",
                    )
                )
        self.session.flush()
        return ids

    def _decisoes(self, conta: ContaORM, modelo: CaixaEx) -> list[UUID]:
        servico = ServiceDecisoes(self.session)
        criadas = []
        for decisao in modelo.decisoes:
            criada = servico.propor(
                conta.id,
                DecisaoCreate(
                    titulo=decisao.titulo,
                    descricao=decisao.descricao,
                    data_limite=agora() + timedelta(days=decisao.dias),
                    opcoes=[OpcaoCreate(titulo=t) for t in decisao.opcoes],
                ),
                self._vinculo(conta, decisao.proposta_por).id,
            )
            criadas.append(criada.id)
            ids = [o.id for o in criada.opcoes]
            for posicao, preferencias in decisao.votos.items():
                servico.votar(
                    criada.id,
                    VotoCreate(preferencias=[ids[i] for i in preferencias]),
                    self.pessoas[posicao].id,
                )
        return criadas

    # --- o que veio depois: plano, depósitos, alertas, conversas, fechamento ---

    def _plano(self, conta: ContaORM, plano: dict[str, str]) -> None:
        for categoria, valor in plano.items():
            categoria_id = self._categoria(categoria)
            if categoria_id is not None:
                self.session.add(PlanoORM(conta_id=conta.id, categoria_id=categoria_id, ano=self.hoje.year,
                                          valor=Decimal(valor), definido_por=self.pessoas[0].id))
        self.session.flush()

    def _depositos(self, conta: ContaORM, depositos: tuple[DepositoEx, ...]) -> None:
        servico = ServiceDepositos(self.session)
        for modelo in depositos:
            criado = servico.criar(conta.id, DepositoCreate(
                nome=modelo.nome, tipo=modelo.tipo, instituicao=modelo.instituicao, textos=list(modelo.textos),
                valor_inicial=Decimal(modelo.inicial),
                data=datetime.combine(self.hoje - timedelta(days=modelo.ha_dias), time(12), tzinfo=FUSO),
            ), self.pessoas[0].id)
            # O aporte é dinheiro guardado, não gasto: não deve pesar como "sem categoria".
            for movimento in criado.movimentos:
                if movimento.transacao_id:
                    transacao = self.session.get(TransacaoORM, movimento.transacao_id)
                    transacao.categoria_id = self._categoria("Transferência")
            self.session.flush()
            if modelo.saldo:
                servico.movimentar(criado.id, MovimentoCreate(tipo="atualizacao", valor=Decimal(modelo.saldo)),
                                   self.pessoas[0].id)

    def _alertas(self, conta: ContaORM, alertas: tuple[AlertaEx, ...]) -> None:
        servico = ServiceAlertas(self.session)
        voce = self.pessoas[0].id
        for modelo in alertas:
            dia = self.hoje + timedelta(days=modelo.em_dias)
            if modelo.desde_anos:
                dia = dia.replace(year=dia.year - modelo.desde_anos, day=min(dia.day, 28) if dia.month == 2 else dia.day)
            criado = servico.criar(AlertaCreate(
                conta_id=conta.id, modelo=modelo.modelo, titulo=modelo.titulo, descricao=modelo.descricao,
                data=dia, repeticao=modelo.repeticao, antecedencias=list(modelo.antecedencias),
                valor=Decimal(modelo.valor) if modelo.valor else None,
                textos=list(modelo.textos), tarefas=list(modelo.tarefas),
            ), voce)
            if modelo.guardado:
                preparado = servico.preparar(criado.id, None, voce)
                self.session.add(ReservaORM(projeto_id=preparado.projeto_id, valor=Decimal(modelo.guardado),
                                            feita_por=voce, motivo="Guardado para o alerta"))
                self.session.flush()
            for indice in modelo.feitas:
                servico.marcar_tarefa(criado.id, indice, True, voce)

    def _comentarios(self, comentarios: tuple[ComentarioEx, ...], alvos: dict[str, list[UUID]]) -> None:
        servico = ServiceComentarios(self.session)
        tipos = {"lancamento": "transacao", "decisao": "decisao", "projeto": "projeto"}
        for modelo in comentarios:
            tipo, indice = modelo.alvo
            texto = modelo.texto
            for posicao, pessoa in enumerate(self.pessoas):
                texto = texto.replace(f"{{@{posicao}}}", f"@{pessoa.apelido}")
            criado = servico.comentar(tipos[tipo], alvos[tipo][indice], ComentarioCreate(texto=texto),
                                      self.pessoas[modelo.quem].id)
            for posicao, emoji in modelo.reacoes.items():
                servico.reagir_ao_comentario(criado.id, emoji, self.pessoas[posicao].id)

    def _fechados(self, voce: UsuarioORM) -> None:
        for meses, nota in self.cenario.fechados:
            ano, mes = divmod(self.hoje.month - 1 - meses, 12)
            self.session.add(FechamentoORM(usuario_id=voce.id, competencia=date(self.hoje.year + ano, mes + 1, 1),
                                           nota=nota))
        self.session.flush()


# ------------------------------------------------------------- portas --


def criar(
    session: Session, modelo: str, origem: OrigemSessao
) -> tuple[SessaoEmitida, UsuarioORM, str]:
    cenario = CENARIOS.get(modelo)
    if cenario is None:
        raise NaoEncontradoError(f"Exemplo {modelo} não existe")
    expira_em = agora() + timedelta(minutes=config.EXEMPLO_DURACAO_MINUTOS)
    voce, destino = MontagemExemplo(session, cenario, expira_em).montar()
    emitida = ServiceSessoes(session, origem).emitir_para(voce, expira_em)
    logger.info("Exemplo %s montado", modelo)
    return emitida, voce, destino


def _do_mesmo_exemplo(session: Session, usuario: UsuarioORM) -> list[UUID]:
    """As pessoas que nasceram junto (mesma marca no e-mail)."""
    marca = usuario.email.split("-", 1)[0]
    return list(
        session.scalars(
            select(UsuarioORM.id).where(
                UsuarioORM.email.like(f"{marca}-%@{DOMINIO}"),
                UsuarioORM.exemplo_expira_em.is_not(None),
            )
        )
    )


def _apagar_pessoas(session: Session, usuarios: list[UUID]) -> None:
    if not usuarios:
        return
    contas = list(
        session.scalars(
            select(ContaORM.id)
            .distinct()
            .outerjoin(MembroORM, MembroORM.conta == ContaORM.id)
            .where(or_(ContaORM.criador.in_(usuarios), MembroORM.membro.in_(usuarios)))
        )
    )
    expurgo.apagar(session, contas, usuarios)
    session.commit()


def encerrar(session: Session, usuario: UsuarioORM) -> None:
    """Sair do exemplo: apaga já, sem esperar o prazo."""
    if not usuario.em_exemplo:
        return
    _apagar_pessoas(session, _do_mesmo_exemplo(session, usuario))


def expurgar(session: Session, momento: datetime | None = None) -> int:
    """Apaga os exemplos vencidos. Devolve quantas pessoas saíram."""
    vencidos = list(
        session.scalars(
            select(UsuarioORM.id).where(UsuarioORM.exemplo_expira_em < (momento or agora()))
        )
    )
    _apagar_pessoas(session, vencidos)
    if vencidos:
        logger.info("Exemplos vencidos apagados: %s pessoas", len(vencidos))
    return len(vencidos)
