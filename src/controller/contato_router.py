import logging
import smtplib

from fastapi import APIRouter

from src import config
from src.notificacao.email import enviar_contato
from src.orm.deps import IpDep, SessionDep
from src.service.erros import IndisponivelError
from src.service.limites import consumir
from src.suporte.contato import ContatoCreate

logger = logging.getLogger("gefi.contato")

router = APIRouter(tags=["Contato"])


@router.post("/contato", status_code=202)
def enviar_mensagem(dados: ContatoCreate, session: SessionDep, ip: IpDep) -> dict:
    """"Entre em contato" da página inicial. Aberto a quem não tem conta.

    O limite vem antes de tudo, inclusive da isca: quem martela o
    formulário é contado igual, preencha a isca ou não.
    """
    consumir(session, "contato:ip", ip, config.LIMITE_CONTATO_IP)

    if dados.site.strip():
        # Responde como se tivesse enviado: dizer "pegamos você" só ensina
        # o robô a deixar o campo em branco.
        logger.info("Contato descartado pela isca (ip %s)", ip)
        return {"enviado": True}

    if not config.CONTATO_EMAIL:
        raise IndisponivelError("O formulário de contato não está configurado")

    try:
        enviar_contato(
            config.CONTATO_EMAIL,
            dados.nome.strip(),
            dados.email,
            dados.mensagem.strip(),
        )
    except (smtplib.SMTPException, OSError) as exc:
        logger.exception("Falha ao encaminhar contato de %s", dados.email)
        raise IndisponivelError(
            "Não foi possível enviar agora. Tente de novo em alguns minutos."
        ) from exc
    return {"enviado": True}
