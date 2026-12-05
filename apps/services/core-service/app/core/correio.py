"""Envio de e-mail.

Com SMTP_HOST configurado, envia pelo servidor SMTP. Sem ele (desenvolvimento),
so registra a mensagem no log do core-service: o link de redefinicao de senha
aparece em `docker compose logs core-service`.
"""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("app.correio")


def enviar_email(destinatario: str, assunto: str, texto: str) -> None:
    if not settings.SMTP_HOST:
        logger.warning(
            "SMTP_HOST vazio: e-mail nao enviado (modo de desenvolvimento).\n"
            "Para: %s\nAssunto: %s\n\n%s",
            destinatario,
            assunto,
            texto,
        )
        return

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
        # Roda depois da resposta: uma falha aqui nao pode derrubar a API.
        logger.exception("Falha ao enviar e-mail para %s.", destinatario)
