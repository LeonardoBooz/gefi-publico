"""Insights e conversas: monta o contexto autorizado e pergunta aos provedores."""

import logging
from dataclasses import asdict
from uuid import UUID

import anthropic
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from src.inteligencia.esquemas import (
    AcaoRead,
    ConversaRead,
    ConversaResumo,
    InsightRead,
    MensagemRead,
    ProvedorRead,
)
from src import config
from src.inteligencia import ia
from src.inteligencia.provedor import CATALOGO, ativos
from src.inteligencia.regras import ProvedorRegras
from src.inteligencia.tipos import Contexto, Resposta
from src.orm.models import AUTOR_GEFI, AUTOR_PESSOA, agora
from src.orm.models import Conta as ContaORM
from src.orm.models import Conversa as ConversaORM
from src.orm.models import InsightDispensado as DispensadoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Mensagem as MensagemORM
from src.orm.models import Usuario as UsuarioORM
from src.service import limites
from src.service.autorizacao import Permissao, garantir
from src.service.contribuicoes import hoje
from src.service.erros import ConflitoError, LimiteExcedidoError, NaoEncontradoError

logger = logging.getLogger("gefi.inteligencia")

TITULO_PADRAO = "Nova conversa"
# Mensagens anteriores que vão junto para a IA: contexto sem conta infinita.
HISTORICO_PARA_IA = 20
CONVERSAS_LISTADAS = 30


class ServiceInteligencia:
    def __init__(self, session: Session) -> None:
        self.session = session

    # A única porta para o que os provedores enxergam. Com foco, `garantir`
    # responde 404 a quem não é membro, como em qualquer rota de caixa.
    def contexto(self, usuario_id: UUID, foco: UUID | None = None) -> Contexto:
        if foco is not None:
            garantir(self.session, Permissao.VER_CONTA, foco, usuario_id)
        stmt = (
            select(ContaORM, MembroORM)
            .join(MembroORM, MembroORM.conta == ContaORM.id)
            .where(MembroORM.membro == usuario_id)
            .order_by(ContaORM.data_criacao)
        )
        if foco is not None:
            stmt = stmt.where(ContaORM.id == foco)
        vinculos = [(conta, membro) for conta, membro in self.session.execute(stmt)]
        return Contexto(
            session=self.session,
            usuario_id=usuario_id,
            vinculos=vinculos,
            hoje=hoje(),
            foco=foco,
        )

    # ------------------------------------------------------------ insights --

    def insights(self, usuario_id: UUID, conta_id: UUID | None = None) -> list[InsightRead]:
        contexto = self.contexto(usuario_id, conta_id)
        dispensados = set(
            self.session.scalars(
                select(DispensadoORM.chave).where(DispensadoORM.usuario_id == usuario_id)
            )
        )
        achados = []
        for provedor in ativos():
            achados += provedor.insights(contexto)
        achados.sort(key=lambda i: -i.peso)
        return [
            InsightRead(
                chave=i.chave,
                tipo=i.tipo,
                titulo=i.titulo,
                texto=i.texto,
                provedor=i.provedor,
                conta_id=i.conta_id,
                conta_nome=i.conta_nome,
                acao=AcaoRead(**asdict(i.acao)) if i.acao else None,
            )
            for i in achados
            if i.chave not in dispensados
        ]

    def dispensar(self, usuario_id: UUID, chave: str) -> None:
        self.session.execute(
            insert(DispensadoORM)
            .values(usuario_id=usuario_id, chave=chave)
            .on_conflict_do_nothing(constraint="uq_insight_dispensado")
        )
        self.session.commit()

    # ---------------------------------------------------------- provedores --

    def provedores(self, usuario_id: UUID) -> list[ProvedorRead]:
        usuario = self.session.get(UsuarioORM, usuario_id)
        saida = []
        for p in CATALOGO:
            estado = p.estado
            if p.id == "ia" and ia.disponivel():
                estado = "ativo" if usuario.ia_consentida_em else "disponivel"
            saida.append(
                ProvedorRead(
                    id=p.id, nome=p.nome, descricao=p.descricao, estado=estado, acessos=list(p.acessos)
                )
            )
        return saida

    def ligar_ia(self, usuario_id: UUID) -> None:
        if not ia.disponivel():
            raise ConflitoError("As respostas por IA ainda não estão disponíveis.")
        usuario = self.session.get(UsuarioORM, usuario_id)
        if usuario.ia_consentida_em is None:
            usuario.ia_consentida_em = agora()
            self.session.commit()

    def desligar_ia(self, usuario_id: UUID) -> None:
        usuario = self.session.get(UsuarioORM, usuario_id)
        usuario.ia_consentida_em = None
        self.session.commit()

    # ----------------------------------------------------------- conversas --

    def listar(self, usuario_id: UUID) -> list[ConversaResumo]:
        conversas = self.session.scalars(
            select(ConversaORM)
            .where(ConversaORM.usuario_id == usuario_id)
            .order_by(ConversaORM.atualizada_em.desc())
            .limit(CONVERSAS_LISTADAS)
        )
        return [ConversaResumo.model_validate(c) for c in conversas]

    def criar(self, usuario_id: UUID, conta_id: UUID | None) -> ConversaRead:
        if conta_id is not None:
            garantir(self.session, Permissao.VER_CONTA, conta_id, usuario_id)
        conversa = ConversaORM(usuario_id=usuario_id, conta_id=conta_id, titulo=TITULO_PADRAO)
        self.session.add(conversa)
        self.session.commit()
        return self._leitura(conversa)

    def buscar(self, usuario_id: UUID, conversa_id: UUID) -> ConversaRead:
        return self._leitura(self._da_pessoa(usuario_id, conversa_id))

    def apagar(self, usuario_id: UUID, conversa_id: UUID) -> None:
        self.session.delete(self._da_pessoa(usuario_id, conversa_id))
        self.session.commit()

    def perguntar(self, usuario_id: UUID, conversa_id: UUID, texto: str) -> list[MensagemRead]:
        conversa = self._da_pessoa(usuario_id, conversa_id)
        texto = texto.strip()
        # Monta o contexto antes de gravar: se a pessoa saiu do caixa em
        # foco, a pergunta falha com 404 e nada fica pela metade.
        contexto = self.contexto(usuario_id, conversa.conta_id)
        contexto.historico = [
            ("user" if m.autor == AUTOR_PESSOA else "assistant", m.texto)
            for m in conversa.mensagens[-HISTORICO_PARA_IA:]
        ]
        pergunta = MensagemORM(conversa=conversa, autor=AUTOR_PESSOA, texto=texto, extras={})

        resposta = self._responder(texto, contexto, self._usa_ia(usuario_id))
        momento = agora()
        pergunta.criada_em = momento
        respondida = MensagemORM(
            conversa=conversa,
            autor=AUTOR_GEFI,
            texto=resposta.texto,
            provedor=resposta.provedor,
            extras={
                "acoes": [asdict(a) for a in resposta.acoes],
                "sugestoes": list(resposta.sugestoes),
            },
            # Um instante depois, para a ordem nunca empatar.
            criada_em=momento.replace(microsecond=min(momento.microsecond + 1, 999999)),
        )
        if conversa.titulo == TITULO_PADRAO:
            conversa.titulo = texto if len(texto) <= 60 else texto[:57].rstrip() + "…"
        conversa.atualizada_em = momento
        self.session.add_all([pergunta, respondida])
        self.session.commit()
        return [self._mensagem(pergunta), self._mensagem(respondida)]

    def _usa_ia(self, usuario_id: UUID) -> bool:
        usuario = self.session.get(UsuarioORM, usuario_id)
        if not (ia.disponivel() and usuario.ia_consentida_em is not None):
            return False
        # Cada pergunta à IA custa; o teto é por pessoa. Passou, as regras
        # respondem (melhor do que recusar a pergunta).
        try:
            limites.consumir(self.session, "pergunta:ia", str(usuario_id), config.LIMITE_PERGUNTA_IA_USUARIO)
        except LimiteExcedidoError:
            return False
        return True

    @staticmethod
    def _responder(texto: str, contexto: Contexto, usar_ia: bool = False) -> Resposta:
        if usar_ia:
            try:
                return ia.ProvedorIA().responder(texto, contexto)
            except anthropic.APIError:
                # Fora do ar, sem crédito, chave errada: as regras seguram.
                logger.exception("IA indisponível; respondendo pelas regras")
        # Em ordem: o primeiro provedor que souber responder, responde.
        for provedor in ativos():
            resposta = provedor.responder(texto, contexto)
            if resposta is not None:
                return resposta
        return ProvedorRegras().nao_entendi()

    def _da_pessoa(self, usuario_id: UUID, conversa_id: UUID) -> ConversaORM:
        conversa = self.session.scalar(
            select(ConversaORM)
            .where(ConversaORM.id == conversa_id)
            .options(selectinload(ConversaORM.mensagens))
        )
        # De outra pessoa é 404, não 403: nem a existência vaza.
        if conversa is None or conversa.usuario_id != usuario_id:
            raise NaoEncontradoError(f"Conversa {conversa_id} não encontrada")
        return conversa

    def _leitura(self, conversa: ConversaORM) -> ConversaRead:
        return ConversaRead(
            id=conversa.id,
            titulo=conversa.titulo,
            conta_id=conversa.conta_id,
            atualizada_em=conversa.atualizada_em,
            mensagens=[self._mensagem(m) for m in conversa.mensagens],
            sugestoes_iniciais=list(ProvedorRegras.SUGESTOES),
        )

    @staticmethod
    def _mensagem(mensagem: MensagemORM) -> MensagemRead:
        extras = mensagem.extras or {}
        return MensagemRead(
            id=mensagem.id,
            autor=mensagem.autor,
            texto=mensagem.texto,
            provedor=mensagem.provedor,
            acoes=[AcaoRead(**a) for a in extras.get("acoes", [])],
            sugestoes=extras.get("sugestoes", []),
            criada_em=mensagem.criada_em,
        )


def _apagar_conversas(session: Session, condicao) -> None:
    ids = select(ConversaORM.id).where(condicao).scalar_subquery()
    session.execute(MensagemORM.__table__.delete().where(MensagemORM.conversa_id.in_(ids)))
    session.execute(ConversaORM.__table__.delete().where(condicao))


def apagar_da_pessoa(session: Session, usuario_id: UUID) -> None:
    """Conversa com o Gefi fala de dinheiro: some junto com a conta."""
    _apagar_conversas(session, ConversaORM.usuario_id == usuario_id)
    session.execute(DispensadoORM.__table__.delete().where(DispensadoORM.usuario_id == usuario_id))


def apagar_do_caixa(session: Session, conta_id: UUID) -> None:
    """Conversas focadas num caixa que deixou de existir."""
    _apagar_conversas(session, ConversaORM.conta_id == conta_id)
