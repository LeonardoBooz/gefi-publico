"""Convites para entrar numa conta.

Entrar numa conta compartilhada não pode ser algo que acontece COM alguém.
A partir do aceite as duas partes veem os lançamentos uma da outra, e isso
não é decisão de um lado só — daí o convite existir em vez de o
administrador simplesmente criar o vínculo.

O convite guarda os papéis propostos e só os aplica no aceite: quem aceita
sabe o que está aceitando, e quem convidou não consegue mudar as condições
depois de a pessoa ter dito sim.
"""

import logging
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.orm.models import (
    CONVITE_ACEITO,
    CONVITE_CANCELADO,
    CONVITE_PENDENTE,
    CONVITE_RECUSADO,
)
from src.orm.models import PAPEL_MEMBRO
from src.orm.models import Conta as ContaORM
from src.orm.models import Convite as ConviteORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Usuario as UsuarioORM
from src.contas.convites import ConviteRead
from src.contas.usuario import UsuarioPublico
from src.orm.models import agora
from src.service import conta_pessoal, contribuicoes
from src.service.erros import ConflitoError, NaoEncontradoError
from src.service import notificacoes

logger = logging.getLogger("gefi.convites")


class ServiceConvites:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    @staticmethod
    def para_leitura(convite: ConviteORM) -> ConviteRead:
        """Montado campo a campo, e não por `model_validate` + `model_copy`.

        `de` e `para` são obrigatórios e não existem no ORM com esses
        nomes: a validação falharia antes de a cópia ter chance de
        preenchê-los.
        """
        return ConviteRead(
            id=convite.id,
            conta_id=convite.conta_id,
            conta_nome=convite.conta.nome,
            situacao=convite.situacao,
            papel=convite.papel,
            contribui_desde=convite.contribui_desde,
            mensagem=convite.mensagem,
            criado_em=convite.criado_em,
            de=UsuarioPublico.model_validate(convite.quem_convidou),
            para=UsuarioPublico.model_validate(convite.quem_foi_convidado),
        )

    def _buscar(self, convite_id: UUID) -> ConviteORM:
        convite = self.session.get(ConviteORM, convite_id)
        if convite is None:
            raise NaoEncontradoError(f"Convite {convite_id} não encontrado")
        return convite

    def convidar(
        self,
        conta_id: UUID,
        convidado_id: UUID,
        convidou_id: UUID,
        *,
        papel: str = PAPEL_MEMBRO,
        mensagem: str = "",
        contribui_desde: date | None = None,
    ) -> ConviteORM:
        if contribui_desde is not None:
            contribui_desde = contribuicoes.mes(contribui_desde)
        conta = self.session.get(ContaORM, conta_id)
        conta_pessoal.recusar_se_pessoal(conta, "convites")
        if conta is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")

        usuario = self.session.get(UsuarioORM, convidado_id)
        if usuario is None or usuario.conta_excluida:
            raise NaoEncontradoError(f"Usuário {convidado_id} não encontrado")

        # As mesmas barreiras de antes, agora no convite. Conta sem e-mail
        # confirmado é conta cuja posse ninguém provou: convidá-la seria
        # convidar quem só digitou o endereço de outra pessoa.
        if not usuario.email_verificado:
            raise ConflitoError(
                "Esta pessoa ainda não confirmou o e-mail e não pode "
                "participar de uma conta."
            )
        if not usuario.conta_ativa:
            raise ConflitoError("Esta pessoa está inativa.")

        ja_membro = self.session.scalars(
            select(MembroORM).where(
                MembroORM.conta == conta_id, MembroORM.membro == convidado_id
            )
        ).first()
        if ja_membro is not None:
            raise ConflitoError("Esta pessoa já é membro desta conta")

        pendente = self.session.scalars(
            select(ConviteORM).where(
                ConviteORM.conta_id == conta_id,
                ConviteORM.convidado == convidado_id,
                ConviteORM.situacao == CONVITE_PENDENTE,
            )
        ).first()
        if pendente is not None:
            # Reenviar atualiza a proposta em vez de empilhar convites —
            # duas notificações para a mesma coisa só confundem quem recebe.
            pendente.papel = papel
            pendente.contribui_desde = contribui_desde
            pendente.mensagem = mensagem
            pendente.convidou = convidou_id
            pendente.criado_em = agora()
            self.session.commit()
            self.session.refresh(pendente)
            return pendente

        convite = ConviteORM(
            conta_id=conta_id,
            convidado=convidado_id,
            convidou=convidou_id,
            papel=papel,
            contribui_desde=contribui_desde,
            mensagem=mensagem,
        )
        self.session.add(convite)
        self.session.commit()
        self.session.refresh(convite)
        logger.info("Convite %s para a conta %s", convite.id, conta_id)
        quem = self.session.get(UsuarioORM, convidou_id)
        notificacoes.notificar(
            self.session,
            [convidado_id],
            "convite",
            f"Convite para {conta.nome}",
            f"{quem.nome} convidou você para participar de {conta.nome}."
            + (f' "{mensagem}"' if mensagem else ""),
            "/contas",
        )
        return convite

    def recebidos(self, usuario_id: UUID) -> list[ConviteORM]:
        """Convites pendentes desta pessoa, mais novos primeiro."""
        return list(
            self.session.scalars(
                select(ConviteORM)
                .where(
                    ConviteORM.convidado == usuario_id,
                    ConviteORM.situacao == CONVITE_PENDENTE,
                )
                .order_by(ConviteORM.criado_em.desc())
            )
        )

    def da_conta(self, conta_id: UUID) -> list[ConviteORM]:
        """Convites pendentes de uma conta, para quem a administra."""
        return list(
            self.session.scalars(
                select(ConviteORM)
                .where(
                    ConviteORM.conta_id == conta_id,
                    ConviteORM.situacao == CONVITE_PENDENTE,
                )
                .order_by(ConviteORM.criado_em.desc())
            )
        )

    def _responder(
        self, convite_id: UUID, usuario_id: UUID, situacao: str
    ) -> ConviteORM:
        """Aceite ou recusa. Só quem foi convidado responde."""
        convite = self._buscar(convite_id)

        # 404 e não 403 quando o convite é de outra pessoa: nem se confirma
        # que aquele id existe.
        if convite.convidado != usuario_id:
            raise NaoEncontradoError(f"Convite {convite_id} não encontrado")

        if convite.situacao != CONVITE_PENDENTE:
            raise ConflitoError(f"Este convite já foi {convite.situacao}")

        convite.situacao = situacao
        convite.respondido_em = agora()
        return convite

    def aceitar(self, convite_id: UUID, usuario_id: UUID) -> MembroORM:
        convite = self._responder(convite_id, usuario_id, CONVITE_ACEITO)

        # A conferência de novo, e não só no envio: entre convidar e
        # aceitar a pessoa pode ter sido adicionada por outro caminho.
        ja_membro = self.session.scalars(
            select(MembroORM).where(
                MembroORM.conta == convite.conta_id,
                MembroORM.membro == usuario_id,
            )
        ).first()
        if ja_membro is not None:
            self.session.commit()
            return ja_membro

        # Sem mês escolhido no convite, a pessoa começa a dever no mês
        # seguinte ao aceite: entrar no dia 30 não cobra o mês inteiro.
        desde = convite.contribui_desde
        if desde is None and convite.conta.contribuicao_valor is not None:
            desde = contribuicoes.mes_seguinte(contribuicoes.hoje())
        membro = MembroORM(
            conta=convite.conta_id,
            membro=usuario_id,
            papel=convite.papel,
            contribui_desde=desde,
        )
        self.session.add(membro)
        self.session.commit()
        self.session.refresh(membro)
        logger.info("Convite %s aceito", convite_id)
        if convite.convidou:
            novo = self.session.get(UsuarioORM, usuario_id)
            notificacoes.notificar(
                self.session,
                [convite.convidou],
                "convite_aceito",
                f"{novo.nome} entrou em {convite.conta.nome}",
                f"{novo.nome} aceitou o seu convite.",
                f"/contas/{convite.conta_id}",
                convite.conta_id,
            )
        return membro

    def recusar(self, convite_id: UUID, usuario_id: UUID) -> None:
        self._responder(convite_id, usuario_id, CONVITE_RECUSADO)
        self.session.commit()

    def cancelar(self, convite_id: UUID, conta_id: UUID) -> None:
        """Retirada do convite por quem administra a conta."""
        convite = self._buscar(convite_id)
        if convite.conta_id != conta_id:
            raise NaoEncontradoError(f"Convite {convite_id} não encontrado")
        if convite.situacao != CONVITE_PENDENTE:
            raise ConflitoError(f"Este convite já foi {convite.situacao}")

        convite.situacao = CONVITE_CANCELADO
        convite.respondido_em = agora()
        self.session.commit()
