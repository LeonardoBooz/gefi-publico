"""Comentários, reações e menções em lançamentos, decisões e projetos.

O caixa é de um grupo, e o dinheiro dele gera conversa: "esse mercado foi
o da festa?", "@bia, manda o comprovante". Em vez de a conversa ir para
outro aplicativo e se perder, ela fica presa ao item de que fala.

Quem vê o item conversa sobre ele (VER_CONTA). Só o autor edita; o autor
e quem administra o caixa apagam. Menção (@apelido) só vale para membro
do caixa e avisa no sino; quem criou o item também é avisado.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.comentarios.esquemas import (
    EMOJIS,
    ComentarioCreate,
    ComentarioRead,
    DiscussaoRead,
    ReacaoResumo,
)
from src.contas.usuario import UsuarioPublico
from src.orm.models import PAPEL_ADMINISTRADOR, agora
from src.orm.models import Comentario as ComentarioORM
from src.orm.models import Decisao as DecisaoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Reacao as ReacaoORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import Usuario as UsuarioORM
from src.service.autorizacao import Permissao, garantir, garantir_acesso_a_transacao
from src.service.erros import NaoEncontradoError, ProibidoError
from src.service.notificacoes import notificar

TIPOS = ("transacao", "decisao", "projeto")
# Mesmo formato do apelido (src/service/apelidos.py), sem colar em e-mail.
MENCAO = re.compile(r"(?<![\w@.])@([a-z0-9][a-z0-9._]{1,18}[a-z0-9])", re.IGNORECASE)


@dataclass(frozen=True)
class Alvo:
    tipo: str
    id: UUID
    conta_id: UUID
    dono_id: UUID | None
    nome: str
    link: str

    @property
    def coluna(self) -> str:
        return f"{self.tipo}_id"


def _trecho(texto: str, tamanho: int = 140) -> str:
    return texto if len(texto) <= tamanho else texto[: tamanho - 1].rstrip() + "…"


class ServiceComentarios:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------ alvo --

    def _membro_para_usuario(self, membro_id: UUID | None) -> UUID | None:
        if membro_id is None:
            return None
        membro = self.session.get(MembroORM, membro_id)
        return membro.membro if membro else None

    def _alvo(self, tipo: str, alvo_id: UUID, usuario_id: UUID) -> tuple[Alvo, MembroORM]:
        if tipo == "transacao":
            conta_id = garantir_acesso_a_transacao(self.session, alvo_id, usuario_id)
            transacao = self.session.get(TransacaoORM, alvo_id)
            alvo = Alvo(tipo, alvo_id, conta_id, transacao.usuario_id, transacao.descricao, "/transacoes")
        elif tipo == "decisao":
            decisao = self.session.get(DecisaoORM, alvo_id)
            if decisao is None:
                raise NaoEncontradoError(f"Decisão {alvo_id} não encontrada")
            alvo = Alvo(tipo, alvo_id, decisao.conta_id, self._membro_para_usuario(decisao.proposta_por),
                        decisao.titulo, "/decisoes")
        elif tipo == "projeto":
            projeto = self.session.get(ProjetoORM, alvo_id)
            if projeto is None:
                raise NaoEncontradoError(f"Projeto {alvo_id} não encontrado")
            alvo = Alvo(tipo, alvo_id, projeto.conta_id, self._membro_para_usuario(projeto.criado_por),
                        projeto.nome, "/projetos")
        else:  # pragma: no cover - as rotas só passam os três tipos
            raise NaoEncontradoError("Item não encontrado")
        membro = garantir(self.session, Permissao.VER_CONTA, alvo.conta_id, usuario_id)
        return alvo, membro

    def _comentario(self, comentario_id: UUID, usuario_id: UUID) -> tuple[ComentarioORM, MembroORM]:
        comentario = self.session.get(ComentarioORM, comentario_id)
        if comentario is None:
            raise NaoEncontradoError(f"Comentário {comentario_id} não encontrado")
        membro = garantir(self.session, Permissao.VER_CONTA, comentario.conta_id, usuario_id)
        return comentario, membro

    def _membros(self, conta_id: UUID) -> dict[UUID, UsuarioORM]:
        return {
            u.id: u for u in self.session.scalars(
                select(UsuarioORM)
                .join(MembroORM, MembroORM.membro == UsuarioORM.id)
                .where(MembroORM.conta == conta_id)
                .order_by(UsuarioORM.nome)
            )
        }

    @staticmethod
    def _mencionados(texto: str, membros: dict[UUID, UsuarioORM]) -> dict[str, UUID]:
        por_apelido = {u.apelido.lower(): u.id for u in membros.values()}
        achados = {}
        for apelido in MENCAO.findall(texto):
            chave = apelido.lower()
            if chave in por_apelido:
                achados[chave] = por_apelido[chave]
        return achados

    # ---------------------------------------------------------- leitura --

    def _reacoes(self, filtro, usuario_id: UUID, membros: dict[UUID, UsuarioORM]) -> dict:
        """Reações agrupadas por alvo: {chave do alvo: [ReacaoResumo]}."""
        grupos: dict = defaultdict(lambda: defaultdict(list))
        for r in self.session.scalars(filtro.order_by(ReacaoORM.criado_em)):
            chave = r.comentario_id or "item"
            grupos[chave][r.emoji].append(r.usuario_id)
        saida = {}
        for chave, por_emoji in grupos.items():
            saida[chave] = [
                ReacaoResumo(
                    emoji=emoji, total=len(quem), minha=usuario_id in quem,
                    quem=[membros[q].nome if q in membros else "Ex-membro" for q in quem],
                )
                for emoji, quem in sorted(por_emoji.items(), key=lambda kv: EMOJIS.index(kv[0]) if kv[0] in EMOJIS else 99)
            ]
        return saida

    def _ler(self, comentario: ComentarioORM, usuario_id: UUID, membro: MembroORM,
             membros: dict[UUID, UsuarioORM], reacoes: dict) -> ComentarioRead:
        meu = comentario.autor_id == usuario_id
        return ComentarioRead(
            id=comentario.id,
            autor=UsuarioPublico.model_validate(comentario.autor),
            texto=comentario.texto,
            criado_em=comentario.criado_em,
            editado_em=comentario.editado_em,
            meu=meu,
            pode_apagar=meu or membro.papel == PAPEL_ADMINISTRADOR,
            mencoes=sorted(self._mencionados(comentario.texto, membros)),
            reacoes=reacoes.get(comentario.id, []),
        )

    def discussao(self, tipo: str, alvo_id: UUID, usuario_id: UUID) -> DiscussaoRead:
        alvo, membro = self._alvo(tipo, alvo_id, usuario_id)
        membros = self._membros(alvo.conta_id)
        coluna = getattr(ComentarioORM, alvo.coluna)
        comentarios = list(self.session.scalars(
            select(ComentarioORM).where(coluna == alvo.id).order_by(ComentarioORM.criado_em)
        ))
        ids = [c.id for c in comentarios]
        reacoes = self._reacoes(
            select(ReacaoORM).where(
                (getattr(ReacaoORM, alvo.coluna) == alvo.id) | ReacaoORM.comentario_id.in_(ids)
            ),
            usuario_id, membros,
        )
        return DiscussaoRead(
            comentarios=[self._ler(c, usuario_id, membro, membros, reacoes) for c in comentarios],
            reacoes=reacoes.get("item", []),
            mencionaveis=[UsuarioPublico.model_validate(u) for u in membros.values() if u.id != usuario_id],
        )

    # ---------------------------------------------------------- escrita --

    def comentar(self, tipo: str, alvo_id: UUID, dados: ComentarioCreate, usuario_id: UUID) -> ComentarioRead:
        alvo, membro = self._alvo(tipo, alvo_id, usuario_id)
        comentario = ComentarioORM(conta_id=alvo.conta_id, autor_id=usuario_id, texto=dados.texto)
        setattr(comentario, alvo.coluna, alvo.id)
        self.session.add(comentario)
        self.session.commit()
        self.session.refresh(comentario)

        membros = self._membros(alvo.conta_id)
        autor = membros.get(usuario_id)
        nome = autor.nome if autor else "Alguém"
        mencionados = set(self._mencionados(dados.texto, membros).values()) - {usuario_id}
        notificar(
            self.session, mencionados, "mencao",
            f"{nome} mencionou você em “{_trecho(alvo.nome, 60)}”",
            _trecho(dados.texto), alvo.link, alvo.conta_id,
        )
        # Quem criou o item fica sabendo da conversa (se ainda é do caixa).
        if alvo.dono_id and alvo.dono_id != usuario_id and alvo.dono_id not in mencionados and alvo.dono_id in membros:
            notificar(
                self.session, {alvo.dono_id}, "comentario",
                f"{nome} comentou em “{_trecho(alvo.nome, 60)}”",
                _trecho(dados.texto), alvo.link, alvo.conta_id,
            )
        return self._ler(comentario, usuario_id, membro, membros, {})

    def editar(self, comentario_id: UUID, dados: ComentarioCreate, usuario_id: UUID) -> ComentarioRead:
        comentario, membro = self._comentario(comentario_id, usuario_id)
        if comentario.autor_id != usuario_id:
            raise ProibidoError("Só quem escreveu o comentário pode editá-lo")
        if dados.texto != comentario.texto:
            comentario.texto = dados.texto
            comentario.editado_em = agora()
            self.session.commit()
        membros = self._membros(comentario.conta_id)
        reacoes = self._reacoes(
            select(ReacaoORM).where(ReacaoORM.comentario_id == comentario.id), usuario_id, membros
        )
        return self._ler(comentario, usuario_id, membro, membros, reacoes)

    def apagar(self, comentario_id: UUID, usuario_id: UUID) -> None:
        comentario, membro = self._comentario(comentario_id, usuario_id)
        if comentario.autor_id != usuario_id and membro.papel != PAPEL_ADMINISTRADOR:
            raise ProibidoError("Só quem escreveu, ou quem administra o caixa, apaga um comentário")
        self.session.delete(comentario)
        self.session.commit()

    def _alternar(self, conta_id: UUID, coluna: str, alvo_id: UUID, emoji: str, usuario_id: UUID) -> None:
        existente = self.session.scalars(
            select(ReacaoORM).where(
                getattr(ReacaoORM, coluna) == alvo_id,
                ReacaoORM.usuario_id == usuario_id,
                ReacaoORM.emoji == emoji,
            )
        ).first()
        if existente:
            self.session.delete(existente)
        else:
            reacao = ReacaoORM(conta_id=conta_id, usuario_id=usuario_id, emoji=emoji)
            setattr(reacao, coluna, alvo_id)
            self.session.add(reacao)
        self.session.commit()

    def reagir(self, tipo: str, alvo_id: UUID, emoji: str, usuario_id: UUID) -> list[ReacaoResumo]:
        """Põe a reação; se já estava, tira (como num aplicativo de mensagens)."""
        alvo, _ = self._alvo(tipo, alvo_id, usuario_id)
        self._alternar(alvo.conta_id, alvo.coluna, alvo.id, emoji, usuario_id)
        membros = self._membros(alvo.conta_id)
        filtro = select(ReacaoORM).where(getattr(ReacaoORM, alvo.coluna) == alvo.id)
        return self._reacoes(filtro, usuario_id, membros).get("item", [])

    def reagir_ao_comentario(self, comentario_id: UUID, emoji: str, usuario_id: UUID) -> list[ReacaoResumo]:
        comentario, _ = self._comentario(comentario_id, usuario_id)
        self._alternar(comentario.conta_id, "comentario_id", comentario.id, emoji, usuario_id)
        membros = self._membros(comentario.conta_id)
        filtro = select(ReacaoORM).where(ReacaoORM.comentario_id == comentario.id)
        return self._reacoes(filtro, usuario_id, membros).get(comentario.id, [])


def contar_comentarios(session: Session, coluna: str, ids: list[UUID]) -> dict[UUID, int]:
    """Quantos comentários cada item tem, numa consulta para a página toda."""
    if not ids:
        return {}
    alvo = getattr(ComentarioORM, coluna)
    return dict(session.execute(
        select(alvo, func.count()).where(alvo.in_(ids)).group_by(alvo)
    ).all())
