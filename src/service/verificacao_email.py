from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import (
    CONFIRMACAO_EMAIL_VALIDADE_HORAS,
    LIMITE_EMAIL_CONTA,
    REDEFINICAO_VALIDADE_HORAS,
)
from src.notificacao.email import enviar_confirmacao, enviar_redefinicao
from src.service import entidades, indicacoes
from src.orm.models import FINALIDADE_CONFIRMACAO, FINALIDADE_REDEFINICAO
from src.orm.models import TokenEmail as TokenEmailORM
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import agora
from src.security import gerar_token, hash_senha, hash_token
from src.service.erros import NaoEncontradoError
from src.service.limites import consumir

ENVIO_POR_FINALIDADE = {
    FINALIDADE_CONFIRMACAO: enviar_confirmacao,
    FINALIDADE_REDEFINICAO: enviar_redefinicao,
}


class ServiceVerificacaoEmail:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    def emitir(
        self, usuario: UsuarioORM, finalidade: str = FINALIDADE_CONFIRMACAO
    ) -> str:
        """Gera um token e dispara o e-mail correspondente.

        Invalida os pendentes da MESMA finalidade: pedir um novo link de
        redefinição não deve derrubar uma confirmação de e-mail em aberto.
        """
        pendentes = self.session.scalars(
            select(TokenEmailORM).where(
                TokenEmailORM.usuario_id == usuario.id,
                TokenEmailORM.finalidade == finalidade,
                TokenEmailORM.usado_em.is_(None),
            )
        ).all()
        for pendente in pendentes:
            pendente.usado_em = agora()

        validade = (
            REDEFINICAO_VALIDADE_HORAS
            if finalidade == FINALIDADE_REDEFINICAO
            else CONFIRMACAO_EMAIL_VALIDADE_HORAS
        )
        token = gerar_token()
        self.session.add(
            TokenEmailORM(
                token_hash=hash_token(token),
                usuario_id=usuario.id,
                email=usuario.email,
                finalidade=finalidade,
                expira_em=agora() + timedelta(hours=validade),
            )
        )
        self.session.commit()

        ENVIO_POR_FINALIDADE[finalidade](usuario.email, token)
        return token

    def _resgatar(self, token: str, finalidade: str) -> TokenEmailORM:
        registro = self.session.scalars(
            select(TokenEmailORM).where(
                TokenEmailORM.token_hash == hash_token(token),
                TokenEmailORM.finalidade == finalidade,
            )
        ).first()

        if registro is None or not registro.esta_valido():
            raise NaoEncontradoError("Token inválido ou expirado")

        # Se o e-mail mudou depois da emissão, o token velho não vale mais.
        if registro.usuario.email != registro.email:
            registro.usado_em = agora()
            self.session.commit()
            raise NaoEncontradoError("Token inválido ou expirado")

        return registro

    def confirmar(self, token: str) -> UsuarioORM:
        registro = self._resgatar(token, FINALIDADE_CONFIRMACAO)
        registro.usado_em = agora()
        ja_confirmado = registro.usuario.email_verificado
        registro.usuario.email_verificado = True
        self.session.commit()
        self.session.refresh(registro.usuario)
        if not ja_confirmado:
            # Agora conta para quem trouxe a pessoa (link de convite).
            indicacoes.ao_confirmar_email(self.session, registro.usuario)
            # E-mail do domínio de uma empresa: pede para entrar nela.
            entidades.ao_confirmar_email(self.session, registro.usuario)
        return registro.usuario

    def reenviar(self, email: str) -> None:
        """Reenvia o link. Silencioso de propósito: não revela cadastro."""
        consumir(self.session, "email:conta", email, LIMITE_EMAIL_CONTA)

        usuario = self.session.scalars(
            select(UsuarioORM).where(UsuarioORM.email == email)
        ).first()

        if usuario is None or usuario.conta_excluida or usuario.email_verificado:
            return

        self.emitir(usuario)

    # --- redefinição de senha -------------------------------------------

    def pedir_redefinicao(self, email: str) -> None:
        """Dispara o link de redefinição. Silencioso, como o reenvio.

        O limite é pelo e-mail submetido, exista ele ou não: contar só os
        que existem faria o 429 denunciar quais endereços estão cadastrados.
        """
        consumir(self.session, "email:conta", email, LIMITE_EMAIL_CONTA)

        usuario = self.session.scalars(
            select(UsuarioORM).where(UsuarioORM.email == email)
        ).first()

        # Conta só-Google não tem senha para redefinir.
        if usuario is None or usuario.conta_excluida or usuario.senha is None:
            return

        self.emitir(usuario, FINALIDADE_REDEFINICAO)

    def redefinir_senha(self, token: str, nova_senha: str) -> UsuarioORM:
        """Troca a senha e destrava a conta bloqueada por força bruta.

        Provar acesso ao e-mail é o que autoriza o desbloqueio — quem estava
        tentando adivinhar a senha não tem a caixa de entrada.
        """
        registro = self._resgatar(token, FINALIDADE_REDEFINICAO)
        usuario = registro.usuario

        registro.usado_em = agora()
        usuario.senha = hash_senha(nova_senha)
        usuario.tentativas_falhas = 0
        usuario.bloqueado_ate = None
        usuario.bloqueado_em = None
        # Quem redefine a senha também comprovou o endereço.
        usuario.email_verificado = True
        self.session.commit()
        self.session.refresh(usuario)
        return usuario
