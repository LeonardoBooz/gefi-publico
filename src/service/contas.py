from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from src.contas.conta import ContaCreate, ContaRead, ContaUpdate
from src.contas.membros import MembroCreate, MembroRead, MembroUpdate
from src.orm.models import (
    DECISAO_ABERTA,
    PAPEIS_DA_TESOURARIA,
    PAPEL_ADMINISTRADOR,
    PROJETO_ABERTO,
    VOTANTES_TODOS,
)
from src.orm.models import ArquivoImportado as ArquivoImportadoORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Decisao as DecisaoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import RegraDecisao as RegraORM
from src.orm.models import TransacaoFinanceira as TransacaoFinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import Voto as VotoORM
from src.inteligencia import servico as inteligencia
from src.service import anexos, conta_pessoal, contribuicoes
from src.service.autorizacao import pode_lancar, tem_voto
from src.service.erros import ConflitoError, NaoEncontradoError
from src.service.regras import ServiceRegras


class ServiceContas:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    def _saldos(self, conta_ids: list[UUID]) -> dict[UUID, Decimal]:
        """Saldo por conta numa única query: créditos somam, débitos subtraem."""
        if not conta_ids:
            return {}

        valor_com_sinal = case(
            (TransacaoFinanceiraORM.credito.is_(True), TransacaoFinanceiraORM.valor),
            else_=-TransacaoFinanceiraORM.valor,
        )
        stmt = (
            select(TransaoContaORM.conta_id, func.sum(valor_com_sinal))
            .join(
                TransacaoFinanceiraORM,
                TransacaoFinanceiraORM.transacao == TransaoContaORM.transacao_id,
            )
            .where(TransaoContaORM.conta_id.in_(conta_ids))
            .group_by(TransaoContaORM.conta_id)
        )
        saldos = {conta_id: total for conta_id, total in self.session.execute(stmt)}
        return {conta_id: saldos.get(conta_id, Decimal(0)) for conta_id in conta_ids}

    def _reservados(self, conta_ids: list[UUID]) -> dict[UUID, Decimal]:
        """Quanto está comprometido com projetos ainda abertos.

        Derivado, como o saldo: a soma das reservas (diretas ou vindas de
        decisão aprovada) dos projetos em aberto. Projeto concluído ou
        cancelado sai da conta automaticamente, sem ninguém atualizar nada.
        """
        if not conta_ids:
            return {}

        stmt = (
            select(ProjetoORM.conta_id, func.sum(ReservaORM.valor))
            .join(ProjetoORM, ProjetoORM.id == ReservaORM.projeto_id)
            .where(
                ProjetoORM.situacao == PROJETO_ABERTO,
                ProjetoORM.conta_id.in_(conta_ids),
            )
            .group_by(ProjetoORM.conta_id)
        )
        reservados = {conta_id: total for conta_id, total in self.session.execute(stmt)}
        return {
            conta_id: reservados.get(conta_id) or Decimal(0) for conta_id in conta_ids
        }

    def _papeis(self, conta_ids: list[UUID], usuario_id: UUID) -> dict[UUID, MembroORM]:
        """Vínculo do usuário em cada conta, numa consulta só."""
        if not conta_ids:
            return {}
        vinculos = self.session.scalars(
            select(MembroORM).where(
                MembroORM.conta.in_(conta_ids), MembroORM.membro == usuario_id
            )
        )
        return {v.conta: v for v in vinculos}

    def _para_leitura(
        self, contas: list[ContaORM], para: UUID | None = None
    ) -> list[ContaRead]:
        ids = [conta.id for conta in contas]
        saldos = self._saldos(ids)
        reservados = self._reservados(ids)
        papeis = self._papeis(ids, para) if para is not None else {}

        # Quem vota sai da regra da conta; sem regra, todos votam.
        regras = {
            r.id: r.quem_vota
            for r in self.session.scalars(
                select(RegraORM).where(
                    RegraORM.id.in_(
                        [c.regras_decisao_id for c in contas if c.regras_decisao_id]
                    )
                )
            )
        }

        lidas = []
        for conta in contas:
            vinculo = papeis.get(conta.id)
            saldo = saldos.get(conta.id, Decimal(0))
            reservado = reservados.get(conta.id, Decimal(0))
            quem_vota = regras.get(conta.regras_decisao_id, VOTANTES_TODOS)
            lidas.append(
                ContaRead.model_validate(conta).model_copy(
                    update={
                        "saldo": saldo,
                        "reservado": reservado,
                        "livre": saldo - reservado,
                        "meu_papel": vinculo.papel if vinculo else None,
                        "posso_lancar": bool(vinculo and pode_lancar(conta, vinculo)),
                        "posso_movimentar": bool(
                            vinculo and vinculo.papel in PAPEIS_DA_TESOURARIA
                        ),
                        "posso_gerir": bool(
                            vinculo and vinculo.papel == PAPEL_ADMINISTRADOR
                        ),
                        "posso_votar": bool(
                            vinculo and tem_voto(quem_vota, vinculo.papel)
                        ),
                    }
                )
            )
        return lidas

    def livre(self, conta_id: UUID) -> Decimal:
        """Quanto ainda dá para comprometer nesta conta."""
        return self._saldos([conta_id])[conta_id] - self._reservados([conta_id])[
            conta_id
        ]

    def listar_contas_de_um_usuario(self, usuario_id: UUID) -> list[ContaRead]:
        """Contas em que o usuário é membro — um único join, sem N+1."""
        stmt = (
            select(ContaORM)
            .join(MembroORM, MembroORM.conta == ContaORM.id)
            .where(MembroORM.membro == usuario_id)
            .order_by(ContaORM.data_criacao)
        )
        return self._para_leitura(list(self.session.scalars(stmt)), usuario_id)

    def buscar(self, conta_id: UUID, para: UUID | None = None) -> ContaRead:
        conta = self.session.get(ContaORM, conta_id)
        if conta is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")
        return self._para_leitura([conta], para)[0]

    def criar(self, dados: ContaCreate, criador: UUID) -> ContaRead:
        if self.session.get(UsuarioORM, criador) is None:
            raise NaoEncontradoError(f"Usuário {criador} não encontrado")

        if dados.regras_decisao_id is not None:
            # A conta ainda não existe, então só predefinição serve aqui.
            ServiceRegras(self.session).garantir_utilizavel(
                dados.regras_decisao_id, conta_id=None
            )

        conta = ContaORM(**dados.model_dump(), criador=criador)
        self.session.add(conta)
        self.session.flush()

        # Quem cria administra; depois distribui os papéis.
        self.session.add(
            MembroORM(membro=criador, conta=conta.id, papel=PAPEL_ADMINISTRADOR)
        )
        self.session.commit()
        self.session.refresh(conta)
        return self._para_leitura([conta], criador)[0]

    def atualizar(
        self, conta_id: UUID, dados: ContaUpdate, para: UUID | None = None
    ) -> ContaRead:
        conta = self.session.get(ContaORM, conta_id)
        if conta is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")

        if dados.regras_decisao_id is not None:
            ServiceRegras(self.session).garantir_utilizavel(
                dados.regras_decisao_id, conta_id
            )

        inicio_antes = conta.contribuicao_inicio
        for campo, valor in dados.model_dump(exclude_unset=True).items():
            setattr(conta, campo, valor)
        contribuicoes.validar_configuracao(self.session, conta, inicio_antes)

        self.session.commit()
        self.session.refresh(conta)
        return self._para_leitura([conta], para)[0]

    def remover(self, conta_id: UUID) -> None:
        conta = self.session.get(ContaORM, conta_id)
        if conta is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")
        # Vai embora só junto com o usuário; sem ela a importação não teria
        # para onde ir.
        conta_pessoal.recusar_se_pessoal(conta, "remoção")

        vinculos = self.session.scalars(
            select(TransaoContaORM).where(TransaoContaORM.conta_id == conta_id)
        ).first()
        if vinculos is not None:
            raise ConflitoError("Conta possui transações e não pode ser removida")

        # Anexos antes das contribuições: o comprovante aponta o pagamento.
        anexos.apagar_do_caixa(self.session, conta_id)
        contribuicoes.remover_do_caixa(self.session, conta_id)
        inteligencia.apagar_do_caixa(self.session, conta_id)
        self.session.execute(
            MembroORM.__table__.delete().where(MembroORM.conta == conta_id)
        )
        # Registro de extrato sem lançamento nenhum (um arquivo só com o
        # saldo anterior, por exemplo) não deve segurar a remoção.
        self.session.execute(
            ArquivoImportadoORM.__table__.delete().where(
                ArquivoImportadoORM.conta_id == conta_id
            )
        )
        self.session.delete(conta)
        self.session.commit()

    def adicionar_membro(self, conta_id: UUID, dados: MembroCreate) -> MembroORM:
        """Cria o vínculo. NÃO é o caminho de entrada numa conta.

        Não há endpoint que chegue aqui: entrar numa conta exige o aceite
        de um convite (ver `ServiceConvites`). Sobrou como a primitiva que
        o aceite usa, e que o seed de demonstração usa para montar contas
        prontas sem encenar uma troca de convites.
        """
        conta = self.session.get(ContaORM, conta_id)
        if conta is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")
        conta_pessoal.recusar_se_pessoal(conta, "membros")

        usuario = self.session.get(UsuarioORM, dados.membro)
        if usuario is None or usuario.conta_excluida:
            raise NaoEncontradoError(f"Usuário {dados.membro} não encontrado")

        # Conta sem e-mail confirmado é conta cuja posse ninguém provou:
        # qualquer pessoa pode cadastrar o endereço de outra. Dar a ela
        # acesso a dados financeiros de terceiros seria entregar a conta a
        # quem só digitou um e-mail. A mesma exigência que o login faz.
        if not usuario.email_verificado:
            raise ConflitoError(
                "Este usuário ainda não confirmou o e-mail e não pode "
                "participar de uma conta."
            )

        if not usuario.conta_ativa:
            raise ConflitoError("Este usuário está inativo.")

        membro = MembroORM(conta=conta_id, **dados.model_dump())
        self.session.add(membro)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflitoError("Usuário já é membro desta conta") from exc
        self.session.refresh(membro)
        return membro

    def remover_membro(self, conta_id: UUID, membro_id: UUID) -> None:
        """Tira o acesso de alguém à conta — e só o acesso.

        Nada do que a pessoa fez é apagado junto. Os lançamentos que ela
        registrou continuam na conta, porque o dinheiro se moveu de fato;
        apagá-los mudaria o saldo de todo mundo por causa de uma decisão
        sobre acesso.

        O que impede a saída é o histórico preso ao vínculo: no banco, a
        decisão proposta, o projeto criado e o voto já apurado apontam para
        a linha de MEMBROS. Removê-la levaria esse registro junto, então a
        saída é recusada e a mensagem diz exatamente o que a segura.

        Voto em decisão ainda ABERTA é a exceção: não é registro, é
        intenção — e quem saiu da conta não opina no que ela ainda vai
        decidir. Esse some, e a apuração passa a contar sem ele.
        """
        membro = self.session.get(MembroORM, membro_id)
        if membro is None or membro.conta != conta_id:
            raise NaoEncontradoError(f"Membro {membro_id} não encontrado na conta")

        # Mesma trava de `atualizar_papeis`: caixa sem administrador fica sem
        # ninguém que possa geri-lo, inclusive para desfazer isto.
        if membro.papel == PAPEL_ADMINISTRADOR and not self._outro_administrador(
            conta_id, membro_id
        ):
            raise ConflitoError(
                "O caixa ficaria sem nenhum administrador. Torne outra pessoa "
                "administradora antes de remover esta."
            )

        decisao = self.session.scalars(
            select(DecisaoORM.titulo).where(DecisaoORM.proposta_por == membro_id)
        ).first()
        if decisao is not None:
            raise ConflitoError(
                f'Esta pessoa propôs a decisão "{decisao}". Remover o vínculo '
                "apagaria esse registro, então ela não pode sair da conta."
            )

        projeto = self.session.scalars(
            select(ProjetoORM.nome).where(ProjetoORM.criado_por == membro_id)
        ).first()
        if projeto is not None:
            raise ConflitoError(
                f'Esta pessoa criou o projeto "{projeto}". Remover o vínculo '
                "apagaria esse registro, então ela não pode sair da conta."
            )

        apurada = self.session.scalars(
            select(DecisaoORM.titulo)
            .join(VotoORM, VotoORM.decisao_id == DecisaoORM.id)
            .where(
                VotoORM.membro_id == membro_id,
                DecisaoORM.situacao != DECISAO_ABERTA,
            )
        ).first()
        if apurada is not None:
            raise ConflitoError(
                f'Esta pessoa votou em "{apurada}", que já foi apurada. O voto '
                "faz parte do resultado e não pode ser apagado."
            )

        self.session.execute(delete(VotoORM).where(VotoORM.membro_id == membro_id))
        self.session.delete(membro)
        self.session.commit()

    def atualizar_papeis(
        self, conta_id: UUID, membro_id: UUID, papeis: MembroUpdate
    ) -> MembroORM:
        membro = self.session.get(MembroORM, membro_id)
        if membro is None or membro.conta != conta_id:
            raise NaoEncontradoError(f"Membro {membro_id} não encontrado na conta")

        # Um caixa sem administrador fica sem ninguém para geri-lo.
        if (
            papeis.papel is not None
            and membro.papel == PAPEL_ADMINISTRADOR
            and papeis.papel != PAPEL_ADMINISTRADOR
            and not self._outro_administrador(conta_id, membro_id)
        ):
            raise ConflitoError("O caixa ficaria sem nenhum administrador")

        if papeis.papel is not None:
            membro.papel = papeis.papel
        if papeis.contribui_desde is not None:
            membro.contribui_desde = contribuicoes.mes(papeis.contribui_desde)
            # Quem passou a dever mais tarde não deve os meses de antes.
            contribuicoes.podar(
                self.session, conta_id, membro.contribui_desde, membro.membro
            )
        self.session.commit()
        self.session.refresh(membro)
        return membro

    def _outro_administrador(self, conta_id: UUID, membro_id: UUID) -> bool:
        return (
            self.session.scalars(
                select(MembroORM.id).where(
                    MembroORM.conta == conta_id,
                    MembroORM.papel == PAPEL_ADMINISTRADOR,
                    MembroORM.id != membro_id,
                )
            ).first()
            is not None
        )

    @staticmethod
    def membro_para_leitura(membro: MembroORM) -> MembroRead:
        """Vínculo + identidade pública de quem o ocupa."""
        return MembroRead.model_validate(membro).model_copy(
            update={"email_confirmado": membro.usuario.email_verificado}
        )

    def listar_membros(self, conta_id: UUID) -> list[MembroRead]:
        if self.session.get(ContaORM, conta_id) is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")
        stmt = (
            select(MembroORM)
            .where(MembroORM.conta == conta_id)
            # Sem isto, cada linha da lista dispara a sua própria consulta
            # ao usuário — o N+1 clássico de quem embute a identidade.
            .options(selectinload(MembroORM.usuario))
        )
        return [self.membro_para_leitura(m) for m in self.session.scalars(stmt)]
