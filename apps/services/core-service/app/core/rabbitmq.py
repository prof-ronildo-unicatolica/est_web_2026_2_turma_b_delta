import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager

import aio_pika

from app.core.config import settings

logger = logging.getLogger(__name__)

FILA_SOLICITACOES_RESERVA = "solicitacoes-reserva"
FILA_QUARTO_LIBERADO = "quarto-liberado"
FILA_AUDITORIA_RESERVAS = "auditoria-reservas"
FILA_LOGS_AUDITORIA = "audit.logs"
FILA_NOTIFICACOES_EMAIL = "notificacoes-email"
SUFIXO_DESCARTE = ".dlq"
# Mensagens rejeitadas destas filas (impossiveis de processar) vao para <fila>.dlq
# em vez de sumirem ou voltarem para a fila em loop.
FILAS_COM_DESCARTE = (
    FILA_SOLICITACOES_RESERVA,
    FILA_AUDITORIA_RESERVAS,
    FILA_QUARTO_LIBERADO,
    FILA_NOTIFICACOES_EMAIL,
)
TEMPO_LIMITE_CONEXAO = 5


def mascarar_url(url: str) -> str:
    """Esconde a senha de uma URL antes de escreve-la no log."""
    return re.sub(r"//([^:/@]*):[^@]*@", r"//\1:***@", url)


async def declarar_fila(channel, nome: str):
    """Declara a fila sempre com os mesmos argumentos (o RabbitMQ recusa divergencias)."""
    if nome not in FILAS_COM_DESCARTE:
        return await channel.declare_queue(nome, durable=True)
    descarte = nome + SUFIXO_DESCARTE
    await channel.declare_queue(descarte, durable=True)
    return await channel.declare_queue(
        nome,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": descarte,
        },
    )


@asynccontextmanager
async def abrir_publicador():
    """Abre uma conexao e entrega uma funcao que publica mensagens persistentes.

    O canal usa confirmacao do broker: `publicar` so retorna depois que o
    RabbitMQ aceitou a mensagem, e levanta excecao se a conexao falhar.
    """
    connection = await aio_pika.connect(
        settings.RABBITMQ_URL, timeout=TEMPO_LIMITE_CONEXAO
    )
    async with connection:
        channel = await connection.channel()
        declaradas = set()

        async def publicar(fila: str, corpo: dict, message_id: str | None = None):
            if fila not in declaradas:
                await declarar_fila(channel, fila)
                declaradas.add(fila)
            await channel.default_exchange.publish(
                aio_pika.Message(
                    body=json.dumps(corpo).encode("utf-8"),
                    content_type="application/json",
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    message_id=message_id,
                ),
                routing_key=fila,
            )

        yield publicar


async def publish_event(queue_name: str, event_data: dict):
    """
    Publica um evento JSON assincronamente em uma fila específica do RabbitMQ.
    """
    async with abrir_publicador() as publicar:
        await publicar(queue_name, event_data)


async def conectar_com_retentativa(url: str, espera_maxima: float = 30.0):
    """Conexao robusta para os workers: espera o broker subir em vez de cair."""
    espera = 1.0
    while True:
        try:
            return await aio_pika.connect_robust(url, timeout=TEMPO_LIMITE_CONEXAO)
        except Exception as erro:
            logger.warning(
                "RabbitMQ indisponivel (%s); nova tentativa em %.0fs", erro, espera
            )
            await asyncio.sleep(espera)
            espera = min(espera * 2, espera_maxima)
