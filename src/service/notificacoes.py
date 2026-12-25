"""Notificações: o sino do app, o e-mail e o aparelho, por um caminho só.

Quem quer avisar chama `notificar` DEPOIS do próprio commit. A notificação
é gravada (o sino sempre recebe) e, conforme a preferência de cada pessoa,
sai também por e-mail e por Web Push, em segundo plano: avisar é
conveniência, e a requisição de quem agiu não espera por isso nem falha
por isso.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from src import config
from src.notificacao import push
from src.notificacao.email import enviar_aviso
from src.notificacao.esquemas import (
    InscricaoCreate,
    NotificacaoRead,
    NotificacoesRead,
    PreferenciasRead,
    PreferenciasUpdate,
)
from src.orm.models import InscricaoPush as InscricaoORM
from src.orm.models import Notificacao as NotificacaoORM
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import agora
from src.service.erros import NaoEncontradoError

logger = logging.getLogger("gefi.notificacoes")

_fila = ThreadPoolExecutor(max_workers=4, thread_name_prefix="notificacao")
LISTA = 30


def _em_segundo_plano(tarefa, *args) -> None:
    if config.NOTIFICACOES_EM_SEGUNDO_PLANO:
        _fila.submit(_sem_estourar, tarefa, *args)
    else:
        _sem_estourar(tarefa, *args)


def _sem_estourar(tarefa, *args) -> None:
    try:
        tarefa(*args)
    except Exception:
        logger.exception("Falha ao entregar notificação")


def notificar(
    session: Session,
    usuarios: list[UUID] | set[UUID],
    tipo: str,
    titulo: str,
    texto: str = "",
    link: str = "/",
    conta_id: UUID | None = None,
) -> None:
    """Grava e entrega. Chame depois do commit de quem agiu: faz o seu próprio."""
    ids = set(usuarios)
    if not ids:
        return
    pessoas = session.scalars(
        select(UsuarioORM).where(UsuarioORM.id.in_(ids), UsuarioORM.conta_excluida.is_(False))
    ).all()
    for pessoa in pessoas:
        session.add(NotificacaoORM(
            usuario_id=pessoa.id, conta_id=conta_id, tipo=tipo,
            titulo=titulo[:150], texto=texto[:500], link=link[:300],
        ))
    session.commit()

    por_email = [p.email for p in pessoas if p.notificar_email]
    no_aparelho = [p.id for p in pessoas if p.notificar_dispositivo]
    destinos = []
    if push.ativo() and no_aparelho:
        destinos = [
            push.Destino(i.endpoint, i.p256dh, i.auth)
            for i in session.scalars(select(InscricaoORM).where(InscricaoORM.usuario_id.in_(no_aparelho)))
        ]
    url = f"{config.APP_BASE_URL}{link}"
    for email in por_email:
        _em_segundo_plano(enviar_aviso, email, titulo, texto, url)
    if destinos:
        _em_segundo_plano(_enviar_push, destinos, {"titulo": titulo, "texto": texto, "link": link, "tipo": tipo})


def _enviar_push(destinos: list[push.Destino], mensagem: dict) -> None:
    mortos = [d.endpoint for d in destinos if not push.enviar(d, mensagem)]
    if mortos:
        from src.orm.engine import SessionLocal

        with SessionLocal() as session:
            session.execute(delete(InscricaoORM).where(InscricaoORM.endpoint.in_(mortos)))
            session.commit()


class ServiceNotificacoes:
    def __init__(self, session: Session) -> None:
        self.session = session

    def listar(self, usuario_id: UUID) -> NotificacoesRead:
        linhas = self.session.scalars(
            select(NotificacaoORM)
            .where(NotificacaoORM.usuario_id == usuario_id)
            .order_by(NotificacaoORM.criada_em.desc())
            .limit(LISTA)
        ).all()
        nao_lidas = self.session.scalar(
            select(func.count()).select_from(NotificacaoORM).where(
                NotificacaoORM.usuario_id == usuario_id, NotificacaoORM.lida_em.is_(None)
            )
        )
        return NotificacoesRead(
            itens=[NotificacaoRead.model_validate(n) for n in linhas], nao_lidas=nao_lidas
        )

    def marcar_lida(self, notificacao_id: UUID, usuario_id: UUID) -> None:
        notificacao = self.session.get(NotificacaoORM, notificacao_id)
        if notificacao is None or notificacao.usuario_id != usuario_id:
            raise NaoEncontradoError("Notificação não encontrada")
        notificacao.lida_em = notificacao.lida_em or agora()
        self.session.commit()

    def marcar_todas(self, usuario_id: UUID) -> None:
        self.session.execute(
            update(NotificacaoORM)
            .where(NotificacaoORM.usuario_id == usuario_id, NotificacaoORM.lida_em.is_(None))
            .values(lida_em=agora())
        )
        self.session.commit()

    def preferencias(self, usuario_id: UUID) -> PreferenciasRead:
        usuario = self.session.get(UsuarioORM, usuario_id)
        aparelhos = self.session.scalar(
            select(func.count()).select_from(InscricaoORM).where(InscricaoORM.usuario_id == usuario_id)
        )
        return PreferenciasRead(
            email=usuario.notificar_email,
            dispositivo=usuario.notificar_dispositivo,
            aparelhos=aparelhos,
            push_disponivel=push.ativo(),
            chave_publica=config.VAPID_PUBLICA or None,
        )

    def atualizar_preferencias(self, usuario_id: UUID, dados: PreferenciasUpdate) -> PreferenciasRead:
        usuario = self.session.get(UsuarioORM, usuario_id)
        if dados.email is not None:
            usuario.notificar_email = dados.email
        if dados.dispositivo is not None:
            usuario.notificar_dispositivo = dados.dispositivo
        self.session.commit()
        return self.preferencias(usuario_id)

    def inscrever(self, usuario_id: UUID, dados: InscricaoCreate) -> PreferenciasRead:
        """Mesmo aparelho de novo (ou de outra pessoa no mesmo navegador): troca o dono."""
        existente = self.session.scalars(
            select(InscricaoORM).where(InscricaoORM.endpoint == dados.endpoint)
        ).first()
        if existente is None:
            existente = InscricaoORM(endpoint=dados.endpoint)
            self.session.add(existente)
        existente.usuario_id = usuario_id
        existente.p256dh = dados.p256dh
        existente.auth = dados.auth
        existente.aparelho = dados.aparelho[:120]
        self.session.commit()
        return self.preferencias(usuario_id)

    def desinscrever(self, usuario_id: UUID, endpoint: str) -> PreferenciasRead:
        self.session.execute(
            delete(InscricaoORM).where(
                InscricaoORM.usuario_id == usuario_id, InscricaoORM.endpoint == endpoint
            )
        )
        self.session.commit()
        return self.preferencias(usuario_id)
