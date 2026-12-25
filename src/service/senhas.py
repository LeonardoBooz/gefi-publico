"""Troca de senha por quem já está autenticado.

Separado de `ServiceUsuarios` de propósito. Antes a senha era só mais um
campo do `PUT /usuarios/{id}`, e por isso trocava sem que ninguém provasse
saber a senha antiga — uma sessão emprestada virava posse definitiva da
conta. Exigir a senha atual é reautenticar no momento em que o privilégio
muda, e é o que este módulo existe para garantir.
"""

import logging

from sqlalchemy.orm import Session

from src.autenticacao.sessao import AlteracaoSenhaRequest, SessaoEmitida
from src.orm.models import Sessao as SessaoORM
from src.orm.models import Usuario as UsuarioORM
from src.security import hash_senha, verificar_senha
from src.service.erros import ConflitoError, SenhaAtualIncorretaError
from src.service.sessoes import ServiceSessoes

logger = logging.getLogger("gefi.senhas")

SEM_SENHA_LOCAL = (
    "Esta conta entra por provedor externo e não tem senha local. "
    "Use a recuperação por e-mail para definir uma."
)


class ServiceSenhas:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    def alterar(
        self,
        sessao: SessaoORM,
        usuario: UsuarioORM,
        dados: AlteracaoSenhaRequest,
    ) -> SessaoEmitida:
        """Troca a senha e devolve a sessão nova de quem trocou."""
        if usuario.senha is None:
            # Conta só-Google. Deixar definir a primeira senha com base
            # apenas na sessão ativa seria uma escalada: a senha sobrevive
            # à revogação da sessão, então quem tivesse sequestrado a sessão
            # ganharia acesso permanente. O caminho tem de passar pelo
            # e-mail. (Hoje `pedir_redefinicao` ignora contas sem senha;
            # habilitar a definição da primeira senha é trabalho à parte.)
            raise ConflitoError(SEM_SENHA_LOCAL)

        if not verificar_senha(dados.senha_atual, usuario.senha):
            raise SenhaAtualIncorretaError("Senha atual incorreta")

        if verificar_senha(dados.nova_senha, usuario.senha):
            raise ConflitoError("A nova senha precisa ser diferente da atual")

        usuario.senha = hash_senha(dados.nova_senha)
        # Trocar a senha também destrava o que a força bruta tiver travado:
        # quem sabia a senha antiga é o dono.
        usuario.tentativas_falhas = 0
        usuario.bloqueado_ate = None
        usuario.bloqueado_em = None
        self.session.commit()

        servico = ServiceSessoes(self.session)
        derrubadas = servico.encerrar_todas(usuario.id, exceto=sessao.id)
        logger.info(
            "Senha alterada para %s; %s outras sessoes derrubadas",
            usuario.email,
            derrubadas,
        )
        return servico.rotacionar(sessao, usuario)
