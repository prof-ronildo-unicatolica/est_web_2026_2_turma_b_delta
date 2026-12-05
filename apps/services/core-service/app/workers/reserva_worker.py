"""Worker que processa a fila solicitacoes-reserva.

- Consome uma mensagem por vez (prefetch 1). Com varios workers, a trava do
  quarto no banco garante que pedidos do mesmo quarto sejam processados em serie.
- So confirma o recebimento (ack) depois de gravar o resultado no banco.
- Mensagem impossivel de processar vai para solicitacoes-reserva.dlq.
- Banco fora do ar: a mensagem volta para a fila e e tentada de novo.
- Em paralelo, reenvia o que ficou no outbox quando o RabbitMQ caiu.
"""

import asyncio
import logging
import uuid

from sqlalchemy.exc import InterfaceError, OperationalError

from app.core import database, rabbitmq
from app.core.config import settings
from app.services import outbox_service
from app.services.fila_espera_service import FilaEsperaService
from app.services.pagamento import GatewayPagamentoSimulado
from app.services.processamento_reserva import (
    MensagemInvalidaError,
    ler_reserva_id,
    marcar_erro_processamento,
    processar_solicitacao,
)

logger = logging.getLogger("reserva_worker")
ESPERA_APOS_FALHA_DO_BANCO = 5.0


def processar(reserva_id: uuid.UUID) -> str:
    gateway = GatewayPagamentoSimulado(
        limite_aprovacao=settings.PAGAMENTO_LIMITE_APROVACAO,
        atraso_segundos=settings.PAGAMENTO_ATRASO_SEGUNDOS,
    )
    with database.SessionLocal() as db:
        return processar_solicitacao(db, reserva_id, gateway)


def registrar_erro(reserva_id: uuid.UUID, erro: Exception) -> None:
    try:
        with database.SessionLocal() as db:
            marcar_erro_processamento(db, reserva_id, f"Erro no processamento: {erro}")
    except Exception:
        logger.exception("Nao foi possivel marcar a reserva %s com erro", reserva_id)


async def tratar_mensagem(
    message, processar=processar, espera_banco=ESPERA_APOS_FALHA_DO_BANCO
) -> None:
    try:
        reserva_id = ler_reserva_id(message.body)
    except MensagemInvalidaError as erro:
        logger.error("Mensagem %s descartada: %s", message.message_id, erro)
        await message.reject(requeue=False)
        return

    try:
        resultado = await asyncio.to_thread(processar, reserva_id)
    except MensagemInvalidaError as erro:
        logger.error("Mensagem %s descartada: %s", message.message_id, erro)
        await message.reject(requeue=False)
    except (OperationalError, InterfaceError) as erro:
        logger.warning(
            "Banco indisponivel ao processar %s (%s); a mensagem volta para a fila",
            reserva_id,
            erro.__class__.__name__,
        )
        await asyncio.sleep(espera_banco)
        await message.nack(requeue=True)
    except Exception as erro:
        logger.exception(
            "Erro inesperado na reserva %s; mensagem enviada para a fila de descarte",
            reserva_id,
        )
        await asyncio.to_thread(registrar_erro, reserva_id, erro)
        await message.reject(requeue=False)
    else:
        logger.info("Reserva %s processada: %s", reserva_id, resultado)
        await message.ack()


def notificar_liberacao(reserva_id: uuid.UUID) -> None:
    with database.SessionLocal() as db:
        FilaEsperaService(db).notificar_liberacao(reserva_id)


async def tratar_liberacao(message) -> None:
    try:
        reserva_id = ler_reserva_id(message.body)
    except MensagemInvalidaError:
        await message.reject(requeue=False)
        return

    try:
        await asyncio.to_thread(notificar_liberacao, reserva_id)
    except (OperationalError, InterfaceError):
        logger.exception("Banco indisponível ao verificar o quarto liberado pela reserva %s", reserva_id)
        await asyncio.sleep(ESPERA_APOS_FALHA_DO_BANCO)
        await message.nack(requeue=True)
    except Exception:
        logger.exception("Falha ao verificar o quarto liberado pela reserva %s", reserva_id)
        await message.reject(requeue=False)
    else:
        await message.ack()


async def despachar_outbox_periodicamente(intervalo: float) -> None:
    while True:
        try:
            enviadas = await outbox_service.despachar_pendentes()
            if enviadas:
                logger.info("%d mensagem(ns) do outbox publicada(s)", enviadas)
        except Exception:
            logger.exception("Falha ao despachar o outbox")
        await asyncio.sleep(intervalo)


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
        fila = await rabbitmq.declarar_fila(
            channel, rabbitmq.FILA_SOLICITACOES_RESERVA
        )
        await fila.consume(tratar_mensagem)
        fila_liberacao = await rabbitmq.declarar_fila(channel, rabbitmq.FILA_QUARTO_LIBERADO)
        await fila_liberacao.consume(tratar_liberacao)
        logger.info("Aguardando mensagens na fila '%s'...", fila.name)
        await despachar_outbox_periodicamente(settings.OUTBOX_INTERVALO_SEGUNDOS)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker parado pelo usuario.")
