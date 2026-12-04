
import asyncio
import json
from datetime import datetime

import aio_pika

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.outbox import OutboxEvento


FILA_CATALOGO = "catalogo.hoteis"
TAMANHO_LOTE = 50
INTERVALO_SEM_EVENTOS = 2
INTERVALO_ERRO = 5


async def publicar_lote(channel) -> int:
    """
    Publica eventos pendentes do Outbox no RabbitMQ.

    Os registros ficam bloqueados durante o processamento para
    evitar que dois publishers processem o mesmo evento simultaneamente.
    """
    db = SessionLocal()

    try:
        eventos = (
            db.query(OutboxEvento)
            .filter(OutboxEvento.publicado_em.is_(None))
            .order_by(OutboxEvento.criado_em, OutboxEvento.id)
            .with_for_update(skip_locked=True)
            .limit(TAMANHO_LOTE)
            .all()
        )

        if not eventos:
            db.rollback()
            return 0
        publicados = 0

        for evento in eventos:
            try:
                dados_mensagem = {
                    "id": str(evento.id),
                    "tipo_evento": evento.tipo_evento,
                    "agregado_id": str(evento.agregado_id),
                    "dados": evento.dados,
                    "criado_em": (
                        evento.criado_em.isoformat()
                        if evento.criado_em
                        else None
                    ),
                }

                mensagem = aio_pika.Message(
                    body=json.dumps(
                        dados_mensagem,
                        default=str,
                    ).encode("utf-8"),
                    content_type="application/json",
                    message_id=str(evento.id),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                )

                await channel.default_exchange.publish(
                    mensagem,
                    routing_key=FILA_CATALOGO,
                    mandatory=True,
                )

                # Só marca como publicado após a confirmação do broker.
                evento.publicado_em = datetime.utcnow()
                evento.ultimo_erro = None
                publicados += 1


                print(f"[Outbox] Evento publicado: {evento.id}")

            except Exception as erro:
                evento.tentativas += 1
                evento.ultimo_erro = str(erro)[:2000]

                print(
                    f"[Outbox] Falha ao publicar {evento.id}: {erro}"
                )

        db.commit()
        return publicados

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


async def main():
    print("[Outbox] Iniciando publisher...")

    while True:
        try:
            connection = await aio_pika.connect_robust(
                settings.RABBITMQ_URL
            )

            async with connection:
                channel = await connection.channel(
                    publisher_confirms=True,
                    on_return_raises=True,
                )

                await channel.declare_queue(
                    FILA_CATALOGO,
                    durable=True,
                )

                print(
                    f"[Outbox] Aguardando eventos para a fila "
                    f"'{FILA_CATALOGO}'..."
                )

                while True:
                    quantidade = await publicar_lote(channel)

                    if quantidade == 0:
                        await asyncio.sleep(INTERVALO_SEM_EVENTOS)

        except asyncio.CancelledError:
            raise

        except Exception as erro:
            print(f"[Outbox] Erro no publisher: {erro}")
            print(
                f"[Outbox] Nova tentativa em {INTERVALO_ERRO} segundos..."
            )
            await asyncio.sleep(INTERVALO_ERRO)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("[Outbox] Publisher encerrado.")
