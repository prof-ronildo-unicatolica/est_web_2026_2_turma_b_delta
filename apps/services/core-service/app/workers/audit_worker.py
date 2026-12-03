"""Worker de auditoria: grava no MongoDB os eventos publicados no RabbitMQ.

- audit.logs -> colecao logs_auditoria (eventos gerais, como os do tutorial).
- auditoria-reservas -> colecao historico_auditoria: append-only, so com os
  eventos oficiais das reservas. O _id do documento e o evento_id, entao uma
  reentrega da mesma mensagem nao duplica o registro.

So confirma a mensagem (ack) depois de gravar. Se o MongoDB estiver fora, a
mensagem volta para a fila; se o evento for invalido, vai para a fila de descarte.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from functools import partial

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core import rabbitmq
from app.core.config import settings
from app.models.reserva import EventoAuditoria

logger = logging.getLogger("audit_worker")

COLECAO_LOGS = "logs_auditoria"
COLECAO_HISTORICO = "historico_auditoria"
ESPERA_APOS_FALHA_DO_MONGO = 5.0


class EventoInvalidoError(Exception):
    pass


def ler_objeto_json(corpo: bytes) -> dict:
    try:
        dados = json.loads(corpo)
    except ValueError as erro:
        raise EventoInvalidoError(f"Corpo nao e JSON valido: {erro}") from erro
    if not isinstance(dados, dict):
        raise EventoInvalidoError("O evento deve ser um objeto JSON.")
    return dados


def montar_documento_historico(corpo: bytes) -> dict:
    dados = ler_objeto_json(corpo)
    if dados.get("evento") not in EventoAuditoria.OFICIAIS:
        raise EventoInvalidoError(
            f"Evento fora da lista oficial: {dados.get('evento')!r}."
        )
    if not dados.get("evento_id") or not dados.get("reserva_id"):
        raise EventoInvalidoError("Evento sem evento_id ou reserva_id.")
    return {
        **dados,
        "_id": str(dados["evento_id"]),
        "registrado_em": datetime.now(timezone.utc),
    }


async def _gravar(colecao, documento, message, espera) -> None:
    try:
        await colecao.insert_one(documento)
    except DuplicateKeyError:
        logger.info("Evento %s ja estava registrado (reentrega)", documento["_id"])
    except PyMongoError as erro:
        logger.warning("MongoDB indisponivel (%s); a mensagem volta para a fila", erro)
        await asyncio.sleep(espera)
        await message.nack(requeue=True)
        return
    await message.ack()


async def registrar_historico(
    colecao, message, espera=ESPERA_APOS_FALHA_DO_MONGO
) -> None:
    try:
        documento = montar_documento_historico(message.body)
    except EventoInvalidoError as erro:
        logger.error("Evento descartado: %s", erro)
        await message.reject(requeue=False)
        return
    await _gravar(colecao, documento, message, espera)


async def registrar_log(colecao, message, espera=ESPERA_APOS_FALHA_DO_MONGO) -> None:
    try:
        dados = ler_objeto_json(message.body)
    except EventoInvalidoError as erro:
        logger.error("Log descartado: %s", erro)
        await message.reject(requeue=False)
        return
    documento = {**dados, "timestamp": datetime.now(timezone.utc).isoformat()}
    await _gravar(colecao, documento, message, espera)


async def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    mongo = AsyncIOMotorClient(settings.MONGODB_URL, serverSelectionTimeoutMS=5000)
    banco = mongo[settings.MONGODB_DB]

    logger.info(
        "Conectando ao RabbitMQ: %s", rabbitmq.mascarar_url(settings.RABBITMQ_URL)
    )
    connection = await rabbitmq.conectar_com_retentativa(settings.RABBITMQ_URL)

    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=10)
        fila_logs = await rabbitmq.declarar_fila(channel, rabbitmq.FILA_LOGS_AUDITORIA)
        fila_historico = await rabbitmq.declarar_fila(
            channel, rabbitmq.FILA_AUDITORIA_RESERVAS
        )
        await fila_logs.consume(partial(registrar_log, banco[COLECAO_LOGS]))
        await fila_historico.consume(
            partial(registrar_historico, banco[COLECAO_HISTORICO])
        )
        logger.info(
            "Aguardando mensagens em '%s' e '%s'...", fila_logs.name, fila_historico.name
        )
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker parado pelo usuario.")
