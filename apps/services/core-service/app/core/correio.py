"""Envio de e-mail.

Com SMTP_HOST configurado, envia pelo servidor SMTP (no docker-compose, o
Mailpit: os e-mails aparecem em http://localhost:8025). Sem ele, so registra a
mensagem no log.
"""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("app.correio")


def enviar_email(destinatario: str, assunto: str, texto: str) -> bool:
    """Devolve False se o servidor SMTP falhar; quem chama decide se tenta de novo."""
    if not settings.SMTP_HOST:
        logger.warning(
            "SMTP_HOST vazio: e-mail nao enviado (modo de desenvolvimento).\n"
            "Para: %s\nAssunto: %s\n\n%s",
            destinatario,
            assunto,
            texto,
        )
        return True

    mensagem = EmailMessage()
    mensagem["From"] = settings.SMTP_REMETENTE
    mensagem["To"] = destinatario
    mensagem["Subject"] = assunto
    mensagem.set_content(texto)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_TLS:
                smtp.starttls()
            if settings.SMTP_USUARIO:
                smtp.login(settings.SMTP_USUARIO, settings.SMTP_SENHA)
            smtp.send_message(mensagem)
    except (OSError, smtplib.SMTPException):
        # Uma falha aqui nao pode derrubar a API nem o worker.
        logger.exception("Falha ao enviar e-mail para %s.", destinatario)
        return False
    return True
