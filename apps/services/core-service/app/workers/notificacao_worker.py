"""Worker que envia os avisos por e-mail da fila notificacoes-email.

- O aviso ja chega com os dados do momento do evento; aqui ele so vira e-mail.
- Aviso repetido (o RabbitMQ entregou de novo) nao vira e-mail repetido.
- Servidor de e-mail fora do ar: tenta mais algumas vezes; se continuar
  falhando, a mensagem vai para notificacoes-email.dlq, sem se perder.
- Mensagem impossivel de montar vai direto para a fila de descarte.
- Banco fora do ar: a mensagem volta para a fila e e tentada de novo.
"""

import asyncio
import json
import logging

from sqlalchemy.exc import InterfaceError, OperationalError

from app.core import database, rabbitmq
from app.core.config import settings
from app.services.notificacoes import (
    AvisoInvalidoError,
    FalhaNoEnvioError,
    NotificacaoService,
)

logger = logging.getLogger("notificacao_worker")
TENTATIVAS_DE_ENVIO = 3
ESPERA_ENTRE_TENTATIVAS = 2.0
ESPERA_APOS_FALHA_DO_BANCO = 5.0


def enviar(aviso: dict) -> str:
    with database.SessionLocal() as db:
        return NotificacaoService(db).enviar(aviso)


async def tratar_mensagem(
    message,
    enviar=enviar,
    espera=ESPERA_ENTRE_TENTATIVAS,
    espera_banco=ESPERA_APOS_FALHA_DO_BANCO,
) -> None:
    try:
        aviso = json.loads(message.body)
        if not isinstance(aviso, dict):
            raise ValueError("o aviso deve ser um objeto JSON")
    except ValueError as erro:
        logger.error("Mensagem %s descartada: %s", message.message_id, erro)
        await message.reject(requeue=False)
        return

    for tentativa in range(1, TENTATIVAS_DE_ENVIO + 1):
        try:
            resultado = await asyncio.to_thread(enviar, aviso)
        except FalhaNoEnvioError as erro:
            if tentativa < TENTATIVAS_DE_ENVIO:
                logger.warning("%s Nova tentativa em %.0fs.", erro, espera * tentativa)
                await asyncio.sleep(espera * tentativa)
                continue
            logger.error("%s Aviso enviado para a fila de descarte.", erro)
            await message.reject(requeue=False)
            return
        except AvisoInvalidoError as erro:
            logger.error("Aviso %s descartado: %s", message.message_id, erro)
            await message.reject(requeue=False)
            return
        except (OperationalError, InterfaceError) as erro:
            logger.warning(
                "Banco indisponivel (%s); o aviso volta para a fila.",
                erro.__class__.__name__,
            )
            await asyncio.sleep(espera_banco)
            await message.nack(requeue=True)
            return
        except Exception:
            logger.exception(
                "Erro inesperado no aviso %s; enviado para a fila de descarte.",
                message.message_id,
            )
            await message.reject(requeue=False)
            return
        logger.info(
            "Aviso %s para %s: %s", aviso.get("tipo"), aviso.get("para"), resultado
        )
        await message.ack()
        return


async def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    logger.info(
        "Conectando ao RabbitMQ: %s", rabbitmq.mascarar_url(settings.RABBITMQ_URL)
    )
    connection = await rabbitmq.conectar_com_retentativa(settings.RABBITMQ_URL)

    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        fila = await rabbitmq.declarar_fila(channel, rabbitmq.FILA_NOTIFICACOES_EMAIL)
        await fila.consume(tratar_mensagem)
        logger.info("Aguardando avisos na fila '%s'...", fila.name)
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker parado pelo usuario.")
