"""Resolução de identidade externa -> usuário local.

Concentra a decisão de vincular contas, que é onde mora o risco de tomada
de conta. A regra, em ordem:

1. Já existe vínculo (provedor, sub)  -> é esse usuário, sem ambiguidade.
2. Existe usuário com o mesmo e-mail:
   a. e-mail CONFIRMADO por nós -> vincula. Os dois lados provaram posse
      do endereço, então é a mesma pessoa.
   b. e-mail NÃO confirmado -> vincula, mas apaga a senha local. Aquela
      senha nunca foi provada como sendo do dono do endereço; mantê-la
      deixaria o cadastro anterior com acesso à conta.
3. Ninguém -> cria usuário novo, sem senha.

Em qualquer caso o acesso só é liberado após a nossa confirmação de e-mail.
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.orm.models import IdentidadeExterna as IdentidadeORM
from src.orm.models import Usuario as UsuarioORM
from src.service import apelidos, conta_pessoal, indicacoes
from src.service.google import PROVEDOR, IdentidadeGoogle

logger = logging.getLogger("gefi.identidades")


def resolver_usuario_google(
    session: Session, identidade: IdentidadeGoogle, convite: str | None = None
) -> UsuarioORM:
    vinculo = session.scalars(
        select(IdentidadeORM).where(
            IdentidadeORM.provedor == PROVEDOR,
            IdentidadeORM.sub == identidade.sub,
        )
    ).first()

    if vinculo is not None:
        if vinculo.email_no_provedor != identidade.email:
            vinculo.email_no_provedor = identidade.email
            session.commit()
        return vinculo.usuario

    usuario = session.scalars(
        select(UsuarioORM).where(UsuarioORM.email == identidade.email)
    ).first()

    if usuario is None:
        nome = identidade.nome or identidade.email.split("@")[0]
        usuario = UsuarioORM(
            nome=nome,
            ultimo_nome=identidade.sobrenome,
            email=identidade.email,
            # O Google não tem o conceito, então o apelido sai do e-mail
            # como em qualquer cadastro; a pessoa troca depois no perfil.
            apelido=apelidos.sugerir(session, identidade.email, nome),
            senha=None,
            email_verificado=False,
        )
        # Veio por um link de convite: conta para quem chamou quando confirmar.
        quem = indicacoes.quem_convida(session, convite)
        usuario.convidado_por = quem.id if quem else None
        session.add(usuario)
        session.flush()
        conta_pessoal.criar(session, usuario.id)
        logger.info("Usuário criado via Google: %s", identidade.email)

    elif not usuario.email_verificado and usuario.senha is not None:
        usuario.senha = None
        logger.warning(
            "Conta %s tinha senha sem e-mail confirmado; senha descartada ao "
            "vincular a identidade Google (posse do endereço não comprovada)",
            identidade.email,
        )

    session.add(
        IdentidadeORM(
            provedor=PROVEDOR,
            sub=identidade.sub,
            usuario_id=usuario.id,
            email_no_provedor=identidade.email,
        )
    )
    session.commit()
    session.refresh(usuario)
    return usuario
