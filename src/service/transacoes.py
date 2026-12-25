from uuid import UUID

import datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from src.orm.models import Anexo as AnexoORM
from src.orm.models import agora
from src.orm.models import Conta as ContaORM
from src.orm.models import Deposito as DepositoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import MovimentoDeposito as MovimentoDepositoORM
from src.orm.models import PagamentoContribuicao as PagamentoContribuicaoORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as TransacaoFinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import Usuario as UsuarioORM
from src.service import alertas, anexos
from src.service.comentarios import contar_comentarios
from src.service.categorias import ServiceCategorias
from src.service.erros import ConflitoError, NaoEncontradoError
from src.transacao.filtros import FiltroTransacoes, ResumoTransacoes
from src.transacao.transacao import TransacaoCreate, TransacaoRead, TransacaoUpdate


class ServiceTransacoes:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    def _conta_de(self, transacao_id: UUID) -> UUID | None:
        return self.session.scalars(
            select(TransaoContaORM.conta_id).where(
                TransaoContaORM.transacao_id == transacao_id
            )
        ).first()

    @staticmethod
    def _para_leitura(
        transacao: TransacaoORM,
        financeira: TransacaoFinanceiraORM,
        conta_id: UUID | None = None,
    ) -> TransacaoRead:
        return TransacaoRead(
            id=transacao.id,
            descricao=transacao.descricao,
            usuario_id=transacao.usuario_id,
            conta_id=conta_id,
            origem=transacao.origem,
            identificador_externo=transacao.identificador_externo,
            data_criacao=transacao.data_criacao,
            data_efetivacao=transacao.data_efetivacao,
            data_retorno=transacao.data_retorno,
            valor=financeira.valor,
            credito=financeira.credito,
            categoria_id=transacao.categoria_id,
            categoria_nome=(
                transacao.categoria.nome if transacao.categoria else None
            ),
            categoria_icone=transacao.categoria.icone if transacao.categoria else None,
        )

    def _buscar_orm(
        self, transacao_id: UUID
    ) -> tuple[TransacaoORM, TransacaoFinanceiraORM]:
        transacao = self.session.get(TransacaoORM, transacao_id)
        if transacao is None or transacao.financeira is None:
            raise NaoEncontradoError(f"Transação {transacao_id} não encontrada")
        return transacao, transacao.financeira

    @staticmethod
    def _base(filtro: FiltroTransacoes):
        """O FROM e os WHERE que a lista e o resumo têm em comum.

        Compartilhado de propósito: se cada consulta montasse os próprios
        filtros, o total abaixo da lista somaria um conjunto e a lista
        mostraria outro no primeiro descuido.
        """
        consulta = select(TransacaoORM, TransacaoFinanceiraORM, TransaoContaORM.conta_id).join(
            TransacaoFinanceiraORM,
            TransacaoFinanceiraORM.transacao == TransacaoORM.id,
        ).join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)

        if filtro.conta_id is not None:
            consulta = consulta.where(TransaoContaORM.conta_id == filtro.conta_id)

        if filtro.visivel_para is not None:
            # Restringe às contas em que o usuário é membro.
            contas_do_usuario = select(MembroORM.conta).where(
                MembroORM.membro == filtro.visivel_para
            )
            consulta = consulta.where(
                TransaoContaORM.conta_id.in_(contas_do_usuario)
            )

        if filtro.categoria_id is not None:
            consulta = consulta.where(
                TransacaoORM.categoria_id == filtro.categoria_id
            )

        if filtro.credito is not None:
            consulta = consulta.where(
                TransacaoFinanceiraORM.credito.is_(filtro.credito)
            )

        # As datas chegam como DIA e a coluna é instante. Sem normalizar,
        # "até 30/09" perderia tudo que aconteceu depois da meia-noite
        # daquele dia — quase o dia inteiro.
        if filtro.desde is not None:
            consulta = consulta.where(
                TransacaoORM.data_efetivacao
                >= datetime.datetime.combine(
                    filtro.desde, datetime.time.min, datetime.timezone.utc
                )
            )
        if filtro.ate is not None:
            consulta = consulta.where(
                TransacaoORM.data_efetivacao
                <= datetime.datetime.combine(
                    filtro.ate, datetime.time.max, datetime.timezone.utc
                )
            )

        return consulta

    def listar(
        self,
        conta_id: UUID | None = None,
        visivel_para: UUID | None = None,
        limite: int = 100,
        deslocamento: int = 0,
        filtro: FiltroTransacoes | None = None,
    ) -> list[TransacaoRead]:
        recorte = filtro or FiltroTransacoes(
            conta_id=conta_id, visivel_para=visivel_para
        )
        stmt = (
            self._base(recorte)
            # Sem isto, cada linha da lista dispara uma consulta só
            # para descobrir o nome da categoria.
            .options(selectinload(TransacaoORM.categoria))
            # Mais recente primeiro: é a ordem de um extrato, e era o que o
            # cartão "Últimos lançamentos" prometia enquanto mostrava os
            # mais ANTIGOS — `limite=8` sobre uma lista crescente devolve o
            # começo dela, não o fim.
            #
            # O `id` no fim não é enfeite: com paginação por deslocamento,
            # ordem não determinística faz linhas se repetirem numa página
            # e sumirem de outra. Duas transações no mesmo instante são
            # comuns (importação de extrato cria várias de uma vez).
            .order_by(
                TransacaoORM.data_efetivacao.desc(),
                TransacaoORM.data_criacao.desc(),
                TransacaoORM.id.desc(),
            )
            .limit(limite)
            .offset(deslocamento)
        )
        return self._enriquecer(
            [
                self._para_leitura(transacao, financeira, conta)
                for transacao, financeira, conta in self.session.execute(stmt)
            ]
        )

    def _enriquecer(self, lidas: list[TransacaoRead]) -> list[TransacaoRead]:
        """Depósito e número de anexos de cada uma, em duas consultas para a página toda."""
        if not lidas:
            return lidas
        vinculos = {
            transacao_id: (deposito_id, nome, tipo)
            for transacao_id, deposito_id, nome, tipo in self.session.execute(
                select(
                    MovimentoDepositoORM.transacao_id,
                    DepositoORM.id,
                    DepositoORM.nome,
                    MovimentoDepositoORM.tipo,
                )
                .join(DepositoORM, DepositoORM.id == MovimentoDepositoORM.deposito_id)
                .where(MovimentoDepositoORM.transacao_id.in_([t.id for t in lidas]))
            )
        }
        contagem = dict(
            self.session.execute(
                select(AnexoORM.transacao_id, func.count())
                .where(AnexoORM.transacao_id.in_([t.id for t in lidas]))
                .group_by(AnexoORM.transacao_id)
            ).all()
        )
        conversas = contar_comentarios(self.session, "transacao_id", [t.id for t in lidas])
        for lida in lidas:
            if lida.id in vinculos:
                lida.deposito_id, lida.deposito_nome, lida.deposito_movimento = vinculos[lida.id]
            lida.anexos = contagem.get(lida.id, 0)
            lida.comentarios = conversas.get(lida.id, 0)
        return lidas

    def resumir(self, filtro: FiltroTransacoes) -> ResumoTransacoes:
        """Quanto o recorte soma, sem paginar.

        Uma consulta agregada em vez de somar o que veio na página: com
        paginação, somar a página daria o total DA PÁGINA, e a pessoa
        leria isso como o total do filtro.
        """
        interno = self._base(filtro).subquery()
        entradas = func.coalesce(
            func.sum(
                case((interno.c.credito.is_(True), interno.c.valor), else_=0)
            ),
            0,
        )
        saidas = func.coalesce(
            func.sum(
                case((interno.c.credito.is_(False), interno.c.valor), else_=0)
            ),
            0,
        )
        quantidade, total_entradas, total_saidas = self.session.execute(
            select(func.count(), entradas, saidas).select_from(interno)
        ).one()

        return ResumoTransacoes(
            quantidade=quantidade,
            entradas=total_entradas,
            saidas=total_saidas,
            saldo=total_entradas - total_saidas,
        )

    def buscar(self, transacao_id: UUID) -> TransacaoRead:
        return self._enriquecer(
            [self._para_leitura(*self._buscar_orm(transacao_id), self._conta_de(transacao_id))]
        )[0]

    def criar(self, dados: TransacaoCreate, usuario_id: UUID) -> TransacaoRead:
        if self.session.get(UsuarioORM, usuario_id) is None:
            raise NaoEncontradoError(f"Usuário {usuario_id} não encontrado")
        if self.session.get(ContaORM, dados.conta_id) is None:
            raise NaoEncontradoError(f"Conta {dados.conta_id} não encontrada")

        if dados.categoria_id is not None:
            ServiceCategorias(self.session).garantir_utilizavel(
                dados.categoria_id, dados.conta_id, dados.credito
            )

        transacao = TransacaoORM(
            descricao=dados.descricao,
            usuario_id=usuario_id,
            data_efetivacao=dados.data_efetivacao,
            data_retorno=dados.data_retorno,
            categoria_id=dados.categoria_id,
        )
        if dados.categoria_id is not None:
            transacao.categorizada_por = usuario_id
            transacao.categorizada_em = agora()
        self.session.add(transacao)
        self.session.flush()

        financeira = TransacaoFinanceiraORM(
            valor=dados.valor, credito=dados.credito, transacao=transacao.id
        )
        self.session.add(financeira)
        self.session.add(
            TransaoContaORM(transacao_id=transacao.id, conta_id=dados.conta_id)
        )
        self.session.commit()
        if not dados.credito:
            alertas.depois_de_lancar(self.session, dados.conta_id)
        self.session.refresh(transacao)
        self.session.refresh(financeira)
        return self._para_leitura(transacao, financeira, dados.conta_id)

    def atualizar(
        self, transacao_id: UUID, dados: TransacaoUpdate, usuario_id: UUID | None = None
    ) -> TransacaoRead:
        transacao, financeira = self._buscar_orm(transacao_id)

        alteracoes = dados.model_dump(exclude_unset=True)
        if "categoria_id" in alteracoes and alteracoes["categoria_id"] != transacao.categoria_id:
            # Conta para as conquistas de quem categoriza; tirar a
            # categoria tira também o crédito.
            com = alteracoes["categoria_id"] is not None
            transacao.categorizada_por = usuario_id if com else None
            transacao.categorizada_em = agora() if com else None
        if {"valor", "credito"} & alteracoes.keys():
            self._recusar_se_de_deposito(transacao_id, "alterado em valor ou sentido")
        for campo in ("valor", "credito"):
            if campo in alteracoes:
                setattr(financeira, campo, alteracoes.pop(campo))
        for campo, valor in alteracoes.items():
            setattr(transacao, campo, valor)

        # `data_retorno` é opcional (o model aceita nulo), então comparar
        # sem guarda estoura com TypeError em toda transação lançada sem
        # ela. É a mesma checagem do validador em TransacaoCreate, que já
        # trata o nulo — aqui faltava.
        if (
            transacao.data_retorno is not None
            and transacao.data_retorno < transacao.data_efetivacao
        ):
            self.session.rollback()
            raise ValueError("data_retorno não pode ser anterior à data_efetivacao")

        # Confere DEPOIS de aplicar as mudanças, e sobre o estado final.
        # Trocar entrada por saída invalida a categoria que estava lá — um
        # lançamento marcado "Salário" que vira despesa somaria no lugar
        # errado — e isso só se enxerga olhando o resultado, não o pedido.
        conta_id = self._conta_de(transacao_id)
        if transacao.categoria_id is not None:
            try:
                ServiceCategorias(self.session).garantir_utilizavel(
                    transacao.categoria_id, conta_id, financeira.credito
                )
            except Exception:
                self.session.rollback()
                raise

        self.session.commit()
        self.session.refresh(transacao)
        self.session.refresh(financeira)
        return self._para_leitura(transacao, financeira, conta_id)

    def _recusar_se_de_deposito(self, transacao_id: UUID, acao: str) -> None:
        """Aporte e resgate se desfazem pelo depósito, não pelo lançamento.

        Apagar a saída de um aporte deixaria o dinheiro no depósito sem ter
        saído de lugar nenhum.
        """
        movimento = self.session.scalars(
            select(MovimentoDepositoORM).where(MovimentoDepositoORM.transacao_id == transacao_id)
        ).first()
        if movimento is not None:
            nome = movimento.deposito.nome
            raise ConflitoError(
                f"Este lançamento é um {movimento.tipo} do depósito \"{nome}\" e não pode ser "
                f"{acao}. Desfaça pelo depósito."
            )

    def remover(self, transacao_id: UUID) -> None:
        transacao, financeira = self._buscar_orm(transacao_id)
        self._recusar_se_de_deposito(transacao_id, "apagado")
        # A entrada de uma contribuição confirmada é a prova de que o mês
        # foi pago. Apagá-la deixaria o mês "em dia" sem dinheiro no caixa.
        if self.session.scalars(
            select(PagamentoContribuicaoORM.id).where(
                PagamentoContribuicaoORM.transacao_id == transacao_id
            )
        ).first() is not None:
            raise ConflitoError(
                "Esta entrada veio de uma contribuição confirmada e não pode ser apagada."
            )
        anexos.apagar_da_transacao(self.session, transacao_id)
        self.session.execute(
            TransaoContaORM.__table__.delete().where(
                TransaoContaORM.transacao_id == transacao_id
            )
        )
        self.session.delete(financeira)
        self.session.delete(transacao)
        self.session.commit()
