from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.contas.usuario import UsuarioPublico
from src.decisao.projeto import (
    ReservaCreate,
    ReservaRead,
    ReservaResultado,
    ProjetoConcluir,
    ProjetoCreate,
    ProjetoRead,
    ProjetoUpdate,
)
from src.orm.models import (
    EXCESSO_BLOQUEIA,
    ORIGEM_PROJETO,
    PROJETO_ABERTO,
    PROJETO_CANCELADO,
    PROJETO_CONCLUIDO,
)
from src.orm.models import Conta as ContaORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import agora
from src.service.contas import ServiceContas
from src.service.erros import ConflitoError, NaoEncontradoError


class ServiceProjetos:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    def _reservado(self, projeto_id: UUID) -> Decimal:
        """Soma das reservas: as diretas e as de decisões aprovadas."""
        total = self.session.scalar(
            select(func.sum(ReservaORM.valor)).where(ReservaORM.projeto_id == projeto_id)
        )
        return total or Decimal(0)

    # --- reservar e liberar --------------------------------------------

    def reservar(
        self, projeto_id: UUID, dados: ReservaCreate, membro: MembroORM
    ) -> ReservaResultado:
        """Põe ou tira dinheiro do projeto. Só a tesouraria chega aqui.

        Acima do limite do caixa (`reserva_votacao_acima`), reservar não
        acontece direto: abre uma decisão "reservar X / não reservar", e a
        aprovação gera a reserva (ver `ServiceDecisoes._aprovar`). Liberar
        nunca passa por votação: devolver ao livre não compromete nada.
        """
        projeto = self._buscar_orm(projeto_id)
        if projeto.situacao != PROJETO_ABERTO:
            raise ConflitoError(f"Projeto '{projeto.nome}' não está aberto")
        conta = self.session.get(ContaORM, projeto.conta_id)

        if dados.operacao == "liberar":
            reservado = self._reservado(projeto_id)
            if dados.valor > reservado:
                raise ConflitoError(
                    f"Só há {reservado:.2f} reservado neste projeto para liberar"
                )
            return ReservaResultado(
                reserva=self._gravar(projeto, -dados.valor, membro.membro, dados.motivo)
            )

        livre = ServiceContas(self.session).livre(conta.id)
        if dados.valor > livre:
            raise ConflitoError(
                f"Não cabe: há {livre:.2f} livre no caixa para reservar"
            )

        limite = conta.reserva_votacao_acima
        if limite is not None and dados.valor > limite:
            return ReservaResultado(decisao_id=self._propor(projeto, dados, membro))

        return ReservaResultado(
            reserva=self._gravar(projeto, dados.valor, membro.membro, dados.motivo)
        )

    def _gravar(
        self, projeto: ProjetoORM, valor: Decimal, usuario_id: UUID, motivo: str
    ) -> ReservaRead:
        reserva = ReservaORM(
            projeto_id=projeto.id, valor=valor, feita_por=usuario_id, motivo=motivo.strip()
        )
        self.session.add(reserva)
        self.session.commit()
        self.session.refresh(reserva)
        return self._reserva(reserva)

    def _propor(self, projeto: ProjetoORM, dados: ReservaCreate, membro: MembroORM) -> UUID:
        from datetime import timedelta

        from src.decisao.decisao import DecisaoCreate, OpcaoCreate
        from src.service.decisoes import ServiceDecisoes

        valor = f"{dados.valor:.2f}".replace(".", ",")
        decisao = ServiceDecisoes(self.session).propor(
            projeto.conta_id,
            DecisaoCreate(
                titulo=f"Reservar R$ {valor} para {projeto.nome}"[:100],
                descricao=dados.motivo
                or "Passa do limite que a tesouraria pode reservar sem votação.",
                data_limite=agora() + timedelta(days=7),
                opcoes=[
                    OpcaoCreate(
                        titulo=f"Reservar R$ {valor}", projeto_id=projeto.id, valor=dados.valor
                    ),
                    OpcaoCreate(titulo="Não reservar"),
                ],
            ),
            membro.id,
        )
        return decisao.id

    def listar_reservas(self, projeto_id: UUID) -> list[ReservaRead]:
        reservas = self.session.scalars(
            select(ReservaORM)
            .where(ReservaORM.projeto_id == projeto_id)
            .order_by(ReservaORM.feita_em.desc())
        ).all()
        return [self._reserva(r) for r in reservas]

    @staticmethod
    def _reserva(reserva: ReservaORM) -> ReservaRead:
        return ReservaRead(
            id=reserva.id,
            projeto_id=reserva.projeto_id,
            valor=reserva.valor,
            feita_por=UsuarioPublico.model_validate(reserva.quem_fez),
            feita_em=reserva.feita_em,
            motivo=reserva.motivo,
            decisao_id=reserva.decisao_id,
        )

    def _para_leitura(self, projeto: ProjetoORM) -> ProjetoRead:
        return ProjetoRead.model_validate(projeto).model_copy(
            update={"reservado": self._reservado(projeto.id)}
        )

    def _buscar_orm(self, projeto_id: UUID) -> ProjetoORM:
        projeto = self.session.get(ProjetoORM, projeto_id)
        if projeto is None:
            raise NaoEncontradoError(f"Projeto {projeto_id} não encontrado")
        return projeto

    def listar(self, conta_id: UUID, situacao: str | None = None) -> list[ProjetoRead]:
        stmt = select(ProjetoORM).where(ProjetoORM.conta_id == conta_id)
        if situacao is not None:
            stmt = stmt.where(ProjetoORM.situacao == situacao)
        stmt = stmt.order_by(ProjetoORM.data_criacao)
        return [self._para_leitura(p) for p in self.session.scalars(stmt)]

    def buscar(self, projeto_id: UUID) -> ProjetoRead:
        return self._para_leitura(self._buscar_orm(projeto_id))

    def criar(
        self, conta_id: UUID, dados: ProjetoCreate, membro_id: UUID
    ) -> ProjetoRead:
        projeto = ProjetoORM(
            conta_id=conta_id, criado_por=membro_id, **dados.model_dump()
        )
        self.session.add(projeto)
        self.session.commit()
        self.session.refresh(projeto)
        return self._para_leitura(projeto)

    def atualizar(self, projeto_id: UUID, dados: ProjetoUpdate) -> ProjetoRead:
        projeto = self._buscar_orm(projeto_id)
        if projeto.situacao != PROJETO_ABERTO:
            raise ConflitoError("Projeto encerrado não pode ser alterado")

        for campo, valor in dados.model_dump(exclude_unset=True).items():
            setattr(projeto, campo, valor)

        self.session.commit()
        self.session.refresh(projeto)
        return self._para_leitura(projeto)

    def concluir(
        self, projeto_id: UUID, dados: ProjetoConcluir, usuario_id: UUID
    ) -> ProjetoRead:
        """A compra aconteceu: gera a transação, ou anexa uma importada."""
        projeto = self._buscar_orm(projeto_id)
        if projeto.situacao != PROJETO_ABERTO:
            raise ConflitoError(f"Projeto já está {projeto.situacao}")

        if (dados.valor_efetivo is None) == (dados.transacao_id is None):
            raise ValueError(
                "Informe valor_efetivo (gera a transação) OU transacao_id "
                "(anexa uma existente), nunca os dois"
            )

        conta = self.session.get(ContaORM, projeto.conta_id)
        reservado = self._reservado(projeto_id)

        if conta.exige_alvo_para_concluir and projeto.valor_alvo is not None:
            if reservado < projeto.valor_alvo:
                raise ConflitoError(
                    f"A conta exige o alvo completo: reservado {reservado} "
                    f"de {projeto.valor_alvo}"
                )

        if dados.transacao_id is not None:
            transacao = self._anexar(projeto, dados.transacao_id)
            valor_efetivo = transacao.financeira.valor
        else:
            valor_efetivo = dados.valor_efetivo
            transacao = None

        # Só o que passa do reservado consome saldo livre. A sobra não
        # precisa de checagem: ela volta para o livre sozinha quando o
        # projeto sai de "aberto".
        excedente = valor_efetivo - reservado
        if excedente > 0:
            if conta.ao_exceder_reservado == EXCESSO_BLOQUEIA:
                raise ConflitoError(
                    f"Compra de {valor_efetivo} excede em {excedente} o "
                    f"reservado de {reservado}; a conta exige nova decisão"
                )
            # Só checa saldo quando a transação ainda vai nascer. Numa
            # transação anexada o débito já está no saldo, e cobrar o
            # excedente de novo contaria o mesmo dinheiro duas vezes —
            # barrando a conclusão de uma despesa que já aconteceu.
            if transacao is None:
                livre = ServiceContas(self.session).livre(projeto.conta_id)
                if excedente > livre:
                    raise ConflitoError(
                        f"Faltam {excedente - livre} de saldo livre para "
                        f"cobrir a diferença; alguém precisa creditar a conta"
                    )

        if transacao is None:
            transacao = self._gerar_transacao(
                projeto, valor_efetivo, usuario_id, dados.descricao
            )

        projeto.transacao_id = transacao.id
        projeto.valor_efetivo = valor_efetivo
        projeto.situacao = PROJETO_CONCLUIDO
        projeto.data_conclusao = agora()
        self.session.commit()
        self.session.refresh(projeto)
        return self._para_leitura(projeto)

    def _anexar(self, projeto: ProjetoORM, transacao_id: UUID) -> TransacaoORM:
        transacao = self.session.get(TransacaoORM, transacao_id)
        if transacao is None or transacao.financeira is None:
            raise NaoEncontradoError(f"Transação {transacao_id} não encontrada")

        if transacao.financeira.credito:
            raise ConflitoError("A despesa de um projeto tem de ser um débito")

        vinculo = self.session.scalars(
            select(TransaoContaORM).where(
                TransaoContaORM.transacao_id == transacao_id,
                TransaoContaORM.conta_id == projeto.conta_id,
            )
        ).first()
        if vinculo is None:
            raise ConflitoError("A transação pertence a outra conta")

        ja_usada = self.session.scalars(
            select(ProjetoORM).where(ProjetoORM.transacao_id == transacao_id)
        ).first()
        if ja_usada is not None:
            raise ConflitoError(
                f"Transação já é a despesa do projeto '{ja_usada.nome}'"
            )

        return transacao

    def _gerar_transacao(
        self,
        projeto: ProjetoORM,
        valor: Decimal,
        usuario_id: UUID,
        descricao: str | None,
    ) -> TransacaoORM:
        agora_ = agora()
        transacao = TransacaoORM(
            descricao=(descricao or projeto.nome)[:50],
            usuario_id=usuario_id,
            data_efetivacao=agora_,
            origem=ORIGEM_PROJETO,
        )
        self.session.add(transacao)
        self.session.flush()

        self.session.add(
            FinanceiraORM(valor=valor, credito=False, transacao=transacao.id)
        )
        self.session.add(
            TransaoContaORM(transacao_id=transacao.id, conta_id=projeto.conta_id)
        )
        self.session.flush()
        self.session.refresh(transacao)
        return transacao

    def cancelar(self, projeto_id: UUID) -> ProjetoRead:
        """Libera a reserva sem gerar despesa."""
        projeto = self._buscar_orm(projeto_id)
        if projeto.situacao != PROJETO_ABERTO:
            raise ConflitoError(f"Projeto já está {projeto.situacao}")

        projeto.situacao = PROJETO_CANCELADO
        projeto.data_conclusao = agora()
        self.session.commit()
        self.session.refresh(projeto)
        return self._para_leitura(projeto)
