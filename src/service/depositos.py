"""Depósitos de valor: poupança, fundos, aplicações e títulos.

Um depósito não é lançamento, mas conversa com eles:

- APORTE: dinheiro sai da conta para o depósito. Tem sempre uma SAÍDA na
  conta, apontada (já lançada ou vinda do extrato) ou criada pelo Gefi;
- RESGATE: dinheiro volta do depósito para a conta, por uma ENTRADA, do
  mesmo jeito;
- ATUALIZAÇÃO: o saldo que o banco mostra hoje. É o que faz aparecer o
  rendimento, e não mexe na conta.

O montante inicial é o primeiro aporte: depósito não nasce do nada.

Um lançamento que já existe pode virar aporte (ou resgate) a qualquer
momento: pela tela de lançamentos, ou sozinho, quando a descrição contém o
texto de RECONHECIMENTO do depósito. É o caso da cooperativa que debita a
cota de capital e a aplicação todo mês: o extrato traz "COTA CAPITAL", e
cada linha dessas entra no depósito ao ser importada.
Ver, ver todos e consultar é de qualquer membro; mexer é da tesouraria
(na conta pessoal, o dono).
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from src.depositos.esquemas import (
    DepositoCreate,
    DepositoRead,
    DepositoUpdate,
    LancamentoLivre,
    MovimentoCreate,
    MovimentoRead,
    Reconhecidos,
)
from src.orm.models import (
    MOVIMENTO_APORTE,
    MOVIMENTO_ATUALIZACAO,
    MOVIMENTO_RESGATE,
    ORIGEM_DEPOSITO,
    PAPEIS_DA_TESOURARIA,
    agora,
)
from src.orm.models import Conta as ContaORM
from src.orm.models import Deposito as DepositoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import MovimentoDeposito as MovimentoORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.service import anexos, origem
from src.service.autorizacao import Permissao, garantir
from src.service.erros import ConflitoError, NaoEncontradoError
from src.texto import dobrar

ZERO = Decimal("0.00")
DEPOSITOS_POR_CONTA = 50


def calcular(movimentos: list[MovimentoORM]) -> tuple[Decimal, Decimal, Decimal, datetime | None]:
    """Saldo, aportado, resgatado e a data da última atualização.

    Em ordem de data: aporte soma, resgate subtrai, atualização substitui o
    saldo pelo que o banco mostrou. O rendimento sai da diferença.
    """
    saldo = aportado = resgatado = ZERO
    atualizado_em = None
    for m in sorted(movimentos, key=lambda m: (m.data, m.criado_em)):
        if m.tipo == MOVIMENTO_APORTE:
            saldo += m.valor
            aportado += m.valor
        elif m.tipo == MOVIMENTO_RESGATE:
            saldo -= m.valor
            resgatado += m.valor
        else:
            saldo = m.valor
            atualizado_em = m.data
    return saldo, aportado, resgatado, atualizado_em


def _melhor_texto(deposito: DepositoORM, alvo: str) -> int:
    """Tamanho do texto mais longo do depósito que aparece em `alvo` (0: nenhum)."""
    return max((len(dobrar(t)) for t in deposito.textos or [] if dobrar(t) and dobrar(t) in alvo), default=0)


def que_reconhece(session: Session, conta_id: UUID, descricao: str) -> DepositoORM | None:
    """O depósito aberto da conta com um texto que aparece nesta descrição.

    Sem diferença de maiúscula ou acento. Se mais de um aparece, vale o
    texto mais longo: "COTA CAPITAL ESPECIAL" é mais específico que "COTA".
    """
    alvo = dobrar(descricao)
    candidatos = [
        (tamanho, d)
        for d in session.scalars(
            select(DepositoORM).where(
                DepositoORM.conta_id == conta_id,
                DepositoORM.encerrado_em.is_(None),
            )
        )
        if (tamanho := _melhor_texto(d, alvo))
    ]
    return max(candidatos, key=lambda par: par[0], default=(0, None))[1]


def ao_importar(session: Session, conta_id: UUID, transacao: TransacaoORM, credito: bool, valor: Decimal) -> str | None:
    """Chamado pela importação para cada lançamento novo. Devolve o nome do
    depósito em que entrou, ou None.

    Resgate maior que o saldo do depósito não entra: o lançamento fica
    solto, e a pessoa decide (talvez falte informar o rendimento).
    """
    deposito = que_reconhece(session, conta_id, transacao.descricao)
    if deposito is None:
        return None
    if credito and valor > calcular(deposito.movimentos)[0]:
        return None
    deposito.movimentos.append(
        MovimentoORM(
            tipo=MOVIMENTO_RESGATE if credito else MOVIMENTO_APORTE,
            valor=valor,
            data=transacao.data_efetivacao,
            transacao_id=transacao.id,
            observacao="Reconhecido no extrato",
            criado_por=transacao.usuario_id,
        )
    )
    session.flush()
    return deposito.nome


def apagar_da_conta(session: Session, contas: list[UUID]) -> None:
    """Para o expurgo: os movimentos saem antes dos lançamentos."""
    depositos = select(DepositoORM.id).where(DepositoORM.conta_id.in_(contas))
    session.execute(MovimentoORM.__table__.delete().where(MovimentoORM.deposito_id.in_(depositos)))
    session.execute(DepositoORM.__table__.delete().where(DepositoORM.conta_id.in_(contas)))


class ServiceDepositos:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ---------------------------------------------------------- leitura --

    def listar(self, usuario_id: UUID) -> list[DepositoRead]:
        """Os depósitos de todas as contas em que a pessoa é membro."""
        vinculos = {
            m.conta: m.papel
            for m in self.session.scalars(select(MembroORM).where(MembroORM.membro == usuario_id))
        }
        if not vinculos:
            return []
        depositos = self.session.scalars(
            select(DepositoORM)
            .where(DepositoORM.conta_id.in_(vinculos))
            .options(selectinload(DepositoORM.movimentos))
            .order_by(DepositoORM.encerrado_em.is_not(None), DepositoORM.criado_em)
        ).all()
        return [self._ler(d, vinculos[d.conta_id] in PAPEIS_DA_TESOURARIA, completo=False) for d in depositos]

    def buscar(self, deposito_id: UUID, usuario_id: UUID) -> DepositoRead:
        deposito = self._deposito(deposito_id)
        membro = garantir(self.session, Permissao.VER_CONTA, deposito.conta_id, usuario_id)
        return self._ler(deposito, membro.papel in PAPEIS_DA_TESOURARIA)

    def livres(self, conta_id: UUID, credito: bool, usuario_id: UUID) -> list[LancamentoLivre]:
        """Lançamentos que podem ser apontados como aporte (saída) ou resgate (entrada)."""
        garantir(self.session, Permissao.MOVIMENTAR, conta_id, usuario_id)
        desde = agora() - origem.JANELA_ORIGEM
        return [
            LancamentoLivre(
                id=t.id, data=t.data_efetivacao, descricao=t.descricao, valor=f.valor, credito=f.credito
            )
            for t, f in origem.livres(self.session, conta_id, credito, desde=desde)
        ]

    # ---------------------------------------------------------- escrita --

    def criar(self, conta_id: UUID, dados: DepositoCreate, usuario_id: UUID) -> DepositoRead:
        garantir(self.session, Permissao.MOVIMENTAR, conta_id, usuario_id)
        quantos = len(
            self.session.scalars(
                select(DepositoORM.id).where(
                    DepositoORM.conta_id == conta_id, DepositoORM.encerrado_em.is_(None)
                )
            ).all()
        )
        if quantos >= DEPOSITOS_POR_CONTA:
            raise ConflitoError(f"Limite de {DEPOSITOS_POR_CONTA} depósitos abertos por conta.")

        deposito = DepositoORM(
            conta_id=conta_id,
            nome=dados.nome.strip(),
            tipo=dados.tipo,
            instituicao=dados.instituicao.strip(),
            textos=dados.textos,
            criado_por=usuario_id,
        )
        self.session.add(deposito)
        self.session.flush()
        if dados.valor_inicial is None and dados.origem_id is None:
            # O montante inicial são os débitos que o texto reconhece.
            aportes, _ = self._reconhecer(deposito, usuario_id)
            if aportes == 0:
                self.session.rollback()
                raise ConflitoError(
                    f"Nenhuma saída desta conta contém {', '.join(repr(t) for t in dados.textos)}. "
                    "Informe o valor inicial ou confira o texto."
                )
        else:
            self._movimentar(
                deposito,
                MOVIMENTO_APORTE,
                dados.valor_inicial,
                dados.data,
                dados.origem_id,
                "Montante inicial",
                usuario_id,
            )
        self.session.commit()
        return self.buscar(deposito.id, usuario_id)

    def atualizar(self, deposito_id: UUID, dados: DepositoUpdate, usuario_id: UUID) -> DepositoRead:
        deposito = self._deposito(deposito_id)
        garantir(self.session, Permissao.MOVIMENTAR, deposito.conta_id, usuario_id)
        for campo, valor in dados.model_dump(exclude_unset=True).items():
            if valor is not None:
                setattr(deposito, campo, valor if isinstance(valor, list) else valor.strip())
        self.session.commit()
        return self.buscar(deposito.id, usuario_id)

    def reconhecer(self, deposito_id: UUID, usuario_id: UUID) -> Reconhecidos:
        """Vincula os lançamentos JÁ existentes que contêm o texto do depósito.

        Para quem importou meses de extrato antes de cadastrar o depósito.
        """
        deposito = self._deposito(deposito_id)
        garantir(self.session, Permissao.MOVIMENTAR, deposito.conta_id, usuario_id)
        if deposito.encerrado_em is not None:
            raise ConflitoError("Este depósito está encerrado.")
        if not deposito.textos:
            raise ConflitoError("Defina antes os textos que reconhecem o depósito no extrato.")
        aportes, resgates = self._reconhecer(deposito, usuario_id)
        self.session.commit()
        self.session.expire(deposito)
        return Reconhecidos(aportes=aportes, resgates=resgates, deposito=self.buscar(deposito.id, usuario_id))

    def movimentar(self, deposito_id: UUID, dados: MovimentoCreate, usuario_id: UUID) -> DepositoRead:
        deposito = self._deposito(deposito_id)
        garantir(self.session, Permissao.MOVIMENTAR, deposito.conta_id, usuario_id)
        if deposito.encerrado_em is not None:
            raise ConflitoError("Este depósito está encerrado.")
        self._movimentar(
            deposito, dados.tipo, dados.valor, dados.data, dados.origem_id, dados.observacao, usuario_id
        )
        self.session.commit()
        self.session.expire(deposito)
        return self.buscar(deposito.id, usuario_id)

    def desfazer(self, deposito_id: UUID, movimento_id: UUID, usuario_id: UUID) -> DepositoRead:
        """Desfaz o movimento mais recente (registrado por engano).

        Só o último: desfazer um do meio mudaria o saldo sobre o qual os
        seguintes foram feitos. O montante inicial não se desfaz; para isso
        se exclui o depósito.
        """
        deposito = self._deposito(deposito_id)
        garantir(self.session, Permissao.MOVIMENTAR, deposito.conta_id, usuario_id)
        movimento = self.session.get(MovimentoORM, movimento_id)
        if movimento is None or movimento.deposito_id != deposito.id:
            raise NaoEncontradoError("Movimento não encontrado")
        if movimento.id != self._ultimo(deposito).id:
            raise ConflitoError("Só o movimento mais recente pode ser desfeito.")
        if len(deposito.movimentos) == 1:
            raise ConflitoError("O montante inicial não se desfaz: exclua o depósito.")
        if deposito.encerrado_em is not None:
            raise ConflitoError("Este depósito está encerrado.")
        transacao_id = movimento.transacao_id
        self.session.delete(movimento)
        self.session.flush()
        self._apagar_se_criado_pelo_gefi(transacao_id)
        self.session.commit()
        self.session.expire(deposito)
        return self.buscar(deposito.id, usuario_id)

    def encerrar(self, deposito_id: UUID, usuario_id: UUID) -> DepositoRead:
        deposito = self._deposito(deposito_id)
        garantir(self.session, Permissao.MOVIMENTAR, deposito.conta_id, usuario_id)
        if deposito.encerrado_em is not None:
            raise ConflitoError("Este depósito já está encerrado.")
        saldo = calcular(deposito.movimentos)[0]
        if saldo != ZERO:
            raise ConflitoError("Resgate o saldo antes de encerrar: o dinheiro precisa voltar para a conta.")
        deposito.encerrado_em = agora()
        self.session.commit()
        return self.buscar(deposito.id, usuario_id)

    def excluir(self, deposito_id: UUID, usuario_id: UUID) -> None:
        """Apaga um depósito registrado por engano, e o que o Gefi criou por ele.

        Lançamentos apontados (da pessoa ou do extrato) ficam: só deixam de
        ser aporte ou resgate.
        """
        deposito = self._deposito(deposito_id)
        garantir(self.session, Permissao.MOVIMENTAR, deposito.conta_id, usuario_id)
        transacoes = [m.transacao_id for m in deposito.movimentos if m.transacao_id]
        self.session.delete(deposito)
        self.session.flush()
        for transacao_id in transacoes:
            self._apagar_se_criado_pelo_gefi(transacao_id)
        self.session.commit()

    # ---------------------------------------------------------- internos --

    def _reconhecer(self, deposito: DepositoORM, usuario_id: UUID) -> tuple[int, int]:
        """Vincula, em ordem de data, os lançamentos livres que contêm um dos textos.

        Só os que este depósito reconheceria na importação: se outro
        depósito tem um texto mais específico para a linha, ela é dele.
        """
        candidatos = [
            (t, f)
            for credito in (False, True)
            for t, f in origem.livres(self.session, deposito.conta_id, credito, limite=5000)
            if _melhor_texto(deposito, dobrar(t.descricao))
        ]
        aportes = resgates = 0
        for transacao, financeira in sorted(candidatos, key=lambda par: par[0].data_efetivacao):
            dono = que_reconhece(self.session, deposito.conta_id, transacao.descricao)
            if dono is not None and dono.id != deposito.id:
                continue
            if financeira.credito and financeira.valor > calcular(deposito.movimentos)[0]:
                continue
            deposito.movimentos.append(
                MovimentoORM(
                    tipo=MOVIMENTO_RESGATE if financeira.credito else MOVIMENTO_APORTE,
                    valor=financeira.valor,
                    data=transacao.data_efetivacao,
                    transacao_id=transacao.id,
                    observacao="Reconhecido no extrato",
                    criado_por=usuario_id,
                )
            )
            self.session.flush()
            if financeira.credito:
                resgates += 1
            else:
                aportes += 1
        return aportes, resgates

    def _movimentar(
        self,
        deposito: DepositoORM,
        tipo: str,
        valor: Decimal | None,
        data: datetime | None,
        origem_id: UUID | None,
        observacao: str,
        usuario_id: UUID,
    ) -> MovimentoORM:
        momento = data or agora()
        if momento > agora():
            raise ConflitoError("A data do movimento não pode estar no futuro.")
        transacao_id = None

        if tipo != MOVIMENTO_ATUALIZACAO:
            credito = tipo == MOVIMENTO_RESGATE
            if origem_id is not None:
                financeira = origem.exigir_livre(self.session, origem_id, deposito.conta_id, credito)
                if valor is not None and valor != financeira.valor:
                    raise ConflitoError(
                        "O valor informado difere do lançamento apontado. "
                        "Deixe o valor em branco para usar o do lançamento."
                    )
                valor = financeira.valor
                transacao_id = origem_id
                if data is None:
                    momento = self.session.get(TransacaoORM, origem_id).data_efetivacao
            if tipo == MOVIMENTO_RESGATE:
                saldo = calcular(deposito.movimentos)[0]
                if valor > saldo:
                    raise ConflitoError(
                        f"O resgate passa do saldo do depósito ({saldo:.2f}). "
                        "Se rendeu mais, atualize o saldo antes."
                    )
            if transacao_id is None:
                prefixo = "Resgate de" if credito else "Aporte em"
                transacao = origem.criar(
                    self.session,
                    conta_id=deposito.conta_id,
                    usuario_id=usuario_id,
                    descricao=f"{prefixo} {deposito.nome}",
                    valor=valor,
                    credito=credito,
                    data=momento,
                    origem=ORIGEM_DEPOSITO,
                )
                transacao_id = transacao.id

        movimento = MovimentoORM(
            tipo=tipo,
            valor=valor,
            data=momento,
            transacao_id=transacao_id,
            observacao=observacao.strip(),
            criado_por=usuario_id,
        )
        # Pela coleção, e não só pela sessão: o saldo calculado logo depois
        # (outro movimento na mesma operação) precisa enxergar este.
        deposito.movimentos.append(movimento)
        self.session.flush()
        return movimento

    def _apagar_se_criado_pelo_gefi(self, transacao_id: UUID | None) -> None:
        # Criado pelo Gefi E ainda não adotado pelo extrato: depois de
        # adotado, é o registro do banco e fica.
        if transacao_id is None:
            return
        transacao = self.session.get(TransacaoORM, transacao_id)
        if transacao is None or transacao.origem != ORIGEM_DEPOSITO or transacao.identificador_externo:
            return
        anexos.apagar_da_transacao(self.session, transacao_id)
        self.session.execute(
            TransaoContaORM.__table__.delete().where(TransaoContaORM.transacao_id == transacao_id)
        )
        self.session.execute(FinanceiraORM.__table__.delete().where(FinanceiraORM.transacao == transacao_id))
        self.session.delete(transacao)

    def _deposito(self, deposito_id: UUID) -> DepositoORM:
        deposito = self.session.get(DepositoORM, deposito_id)
        if deposito is None:
            raise NaoEncontradoError(f"Depósito {deposito_id} não encontrado")
        return deposito

    @staticmethod
    def _ultimo(deposito: DepositoORM) -> MovimentoORM:
        return max(deposito.movimentos, key=lambda m: m.criado_em)

    def _ler(self, deposito: DepositoORM, tesouraria: bool, completo: bool = True) -> DepositoRead:
        saldo, aportado, resgatado, atualizado_em = calcular(deposito.movimentos)
        conta = self.session.get(ContaORM, deposito.conta_id)
        movimentos: list[MovimentoRead] = []
        if completo:
            descricoes = {
                t.id: t.descricao
                for t in self.session.scalars(
                    select(TransacaoORM).where(
                        TransacaoORM.id.in_([m.transacao_id for m in deposito.movimentos if m.transacao_id])
                    )
                )
            }
            ultimo = self._ultimo(deposito)
            aberto = deposito.encerrado_em is None
            movimentos = [
                MovimentoRead(
                    id=m.id,
                    tipo=m.tipo,
                    valor=m.valor,
                    data=m.data,
                    transacao_id=m.transacao_id,
                    transacao_descricao=descricoes.get(m.transacao_id),
                    observacao=m.observacao,
                    criado_em=m.criado_em,
                    posso_desfazer=(
                        tesouraria and aberto and m.id == ultimo.id and len(deposito.movimentos) > 1
                    ),
                )
                for m in reversed(deposito.movimentos)
            ]
        return DepositoRead(
            id=deposito.id,
            conta_id=deposito.conta_id,
            conta_nome=conta.nome,
            nome=deposito.nome,
            tipo=deposito.tipo,
            instituicao=deposito.instituicao,
            textos=list(deposito.textos or []),
            criado_em=deposito.criado_em,
            encerrado_em=deposito.encerrado_em,
            saldo=saldo,
            aportado=aportado,
            resgatado=resgatado,
            rendimento=saldo - (aportado - resgatado),
            atualizado_em=atualizado_em,
            posso_movimentar=tesouraria and deposito.encerrado_em is None,
            movimentos=movimentos,
        )
