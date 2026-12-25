"""Envio de e-mail.

Com `SMTP_HOST` definido, envia de verdade via smtplib (biblioteca padrão,
sem dependência nova). Sem ele, registra no log e num arquivo — o bastante
para desenvolver.

Em qualquer dos casos o arquivo recebe uma cópia, porque conferir o link
num `tail -f` é mais rápido do que abrir a caixa de entrada.
"""

import logging
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from src.config import (
    APP_BASE_URL,
    EMAIL_ARQUIVO,
    EMAIL_REMETENTE,
    SMTP_HOST,
    SMTP_PORTA,
    SMTP_SENHA,
    SMTP_TLS,
    SMTP_USUARIO,
)

logger = logging.getLogger("gefi.email")


def _registrar_em_arquivo(assunto: str, email: str, link: str) -> None:
    quando = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}"
    try:
        arquivo = Path(EMAIL_ARQUIVO)
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        with arquivo.open("a", encoding="utf-8") as saida:
            saida.write(f"{quando}  {email}  {assunto}  {link}\n")
    except OSError:
        logger.exception("Falha ao gravar %s", EMAIL_ARQUIVO)


def _montar(assunto: str, destino: str, link: str) -> EmailMessage:
    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = EMAIL_REMETENTE
    mensagem["To"] = destino
    mensagem.set_content(
        f"{assunto}\n\n"
        f"Acesse o link abaixo para continuar:\n{link}\n\n"
        f"Se não foi você que pediu, ignore esta mensagem.\n"
    )
    return mensagem


def _despachar(mensagem: EmailMessage) -> None:
    with smtplib.SMTP(SMTP_HOST, SMTP_PORTA, timeout=10) as servidor:
        if SMTP_TLS:
            servidor.starttls()
        # Mailpit e afins aceitam conexão sem autenticação.
        if SMTP_USUARIO and SMTP_SENHA:
            servidor.login(SMTP_USUARIO, SMTP_SENHA)
        servidor.send_message(mensagem)


def _enviar_por_smtp(assunto: str, destino: str, link: str) -> None:
    _despachar(_montar(assunto, destino, link))


def _sem_caixa_de_entrada(destino: str) -> bool:
    """Pessoas dos exemplos interativos usam um domínio reservado (RFC
    2606) que não existe: não há para quem entregar, nem para registrar."""
    return destino.lower().endswith("@exemplo.invalid")


def _enviar(assunto: str, destino: str, link: str) -> None:
    if _sem_caixa_de_entrada(destino):
        return
    _registrar_em_arquivo(assunto, destino, link)

    if not SMTP_HOST:
        logger.warning("[SIMULADO] %s para %s: %s", assunto, destino, link)
        return

    try:
        _enviar_por_smtp(assunto, destino, link)
        logger.info("%s enviado para %s", assunto, destino)
    except (smtplib.SMTPException, OSError):
        # Não derruba o cadastro: o link fica no arquivo e a pessoa pode
        # pedir reenvio. Falhar aqui com 500 seria pior.
        logger.exception("Falha ao enviar '%s' para %s", assunto, destino)


def enviar_aviso(destino: str, assunto: str, texto: str, link: str) -> None:
    """Aviso de algo que aconteceu num caixa (pagamento declarado, contestado).

    Como a confirmação de e-mail, a falha NÃO sobe: o aviso é conveniência,
    e o que ele avisa já está gravado e visível na tela.
    """
    if _sem_caixa_de_entrada(destino):
        return
    _registrar_em_arquivo(assunto, destino, link)
    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = EMAIL_REMETENTE
    mensagem["To"] = destino
    mensagem.set_content(f"{texto}\n\nAbrir no Gefi:\n{link}\n")

    if not SMTP_HOST:
        logger.warning("[SIMULADO] %s para %s", assunto, destino)
        return
    try:
        _despachar(mensagem)
        logger.info("%s enviado para %s", assunto, destino)
    except (smtplib.SMTPException, OSError):
        logger.exception("Falha ao enviar '%s' para %s", assunto, destino)


def enviar_confirmacao(email: str, token: str) -> None:
    _enviar(
        "Confirme seu e-mail",
        email,
        f"{APP_BASE_URL}/auth/email/confirmar?token={token}",
    )


def enviar_redefinicao(email: str, token: str) -> None:
    _enviar(
        "Redefinicao de senha",
        email,
        f"{APP_BASE_URL}/auth/senha/redefinir?token={token}",
    )


def enviar_vinculo(email: str, token: str) -> None:
    """Prova de que a pessoa tem o e-mail corporativo que quer vincular.

    O link só vale aberto na MESMA conta pessoal que pediu: quem recebe o
    e-mail sem ter pedido não liga nada a ninguém ao clicar.
    """
    enviar_aviso(
        email,
        "Vincular este e-mail a uma conta do Gefi",
        "Alguém pediu, numa conta do Gefi, para vincular este e-mail corporativo. "
        "Se foi você, abra o link logado na sua conta pessoal. Se não foi, ignore: "
        "nada acontece sem o link ser aberto na conta que pediu.",
        f"{APP_BASE_URL}/vincular?token={token}",
    )


def enviar_contato(destino: str, nome: str, email: str, texto: str) -> None:
    """Mensagem do formulário da página inicial.

    Sai do NOSSO remetente (o domínio autenticado na Brevo) e não do e-mail
    do visitante: mandar "From: visitante" seria falsificar o remetente, e
    o SPF/DMARC do domínio dele derrubaria a mensagem. O endereço dele vai
    no Reply-To, então "Responder" já fala com quem escreveu.

    Diferente da confirmação, aqui a falha SOBE: não há link para reenviar
    nem arquivo de onde recuperar a mensagem, e dizer "enviado" a quem
    escreveu seria mentir.
    """
    mensagem = EmailMessage()
    mensagem["Subject"] = f"Contato pelo Gefi: {nome}"
    mensagem["From"] = EMAIL_REMETENTE
    mensagem["To"] = destino
    mensagem["Reply-To"] = email
    mensagem.set_content(f"{nome} <{email}> escreveu:\n\n{texto}\n")

    if not SMTP_HOST:
        logger.warning("[SIMULADO] Contato de %s <%s>: %s", nome, email, texto)
        return
    _despachar(mensagem)
    logger.info("Contato de %s encaminhado", email)


def enviar_sugestao(
    destino: str,
    *,
    protocolo: str,
    nome: str,
    email: str,
    texto: str,
    url: str,
    audio: tuple[bytes, str, str] | None,
) -> None:
    """Sugestão de dentro da aplicação, com o áudio anexado se houver.

    `audio` é (bytes, nome do arquivo, MIME). A falha sobe para quem chamou
    decidir — lá a sugestão já está gravada em disco.
    """
    mensagem = EmailMessage()
    mensagem["Subject"] = f"Sugestão no Gefi: {nome} ({protocolo})"
    mensagem["From"] = EMAIL_REMETENTE
    mensagem["To"] = destino
    mensagem["Reply-To"] = email
    corpo = texto or "(só áudio, em anexo)"
    mensagem.set_content(
        f"{nome} <{email}> enviou uma sugestão.\n"
        f"Tela: {url or '-'}\nProtocolo: {protocolo}\n\n{corpo}\n"
    )
    if audio:
        bruto, nome_arquivo, mime = audio
        principal, secundario = mime.split("/", 1)
        mensagem.add_attachment(
            bruto, maintype=principal, subtype=secundario, filename=nome_arquivo
        )

    if not SMTP_HOST:
        logger.warning("[SIMULADO] Sugestão %s de %s", protocolo, email)
        return
    _despachar(mensagem)
