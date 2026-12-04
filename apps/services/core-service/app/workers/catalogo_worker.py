import asyncio
import json
import sys
import uuid

import aio_pika
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, get_mongo_db
from app.models.hotel import Hotel
from app.models.reserva import Quarto


def montar_documento_hotel(db: Session, hotel: Hotel) -> dict:
    cidade = hotel.cidade

    comodidades = [
        {
            "id": str(comodidade.id),
            "nome": comodidade.nome,
        }
        for comodidade in hotel.comodidades
    ]

    quartos = (
        db.query(Quarto)
        .filter(Quarto.hotel_id == hotel.id)
        .all()
    )

    return {
        "_id": str(hotel.id),
        "nome": hotel.nome,
        "estrelas": hotel.estrelas,
        "endereco": hotel.endereco,
        "latitude": (
            float(hotel.latitude)
            if hotel.latitude is not None
            else None
        ),
        "longitude": (
            float(hotel.longitude)
            if hotel.longitude is not None
            else None
        ),
        "descricao": hotel.descricao,
        "cidade": {
            "id": str(cidade.id),
            "nome": cidade.nome,
            "uf": cidade.uf,
            "limite_geojson": cidade.limite_geojson,
        },
        "comodidades": comodidades,
        "quartos": [
            {
                "id": str(quarto.id),
                "numero": quarto.numero,
                "tipo": quarto.tipo,
                "capacidade": quarto.capacidade,
                "preco_diaria": float(quarto.preco_diaria),
            }
            for quarto in quartos
        ],
    }


async def reconstruir_catalogo():
    """Reconstrói a projeção MongoDB usando o catálogo do PostgreSQL."""
    db: Session = SessionLocal()

    try:
        mongo_db = get_mongo_db()
        colecao = mongo_db["catalogo_hoteis"]

        hoteis = db.query(Hotel).all()
        ids_validos = []

        for hotel in hoteis:
            if not hotel.ativo:
                continue

            documento = montar_documento_hotel(db, hotel)

            await colecao.replace_one(
                {"_id": documento["_id"]},
                documento,
                upsert=True,
            )

            ids_validos.append(documento["_id"])

        # Evita apagar a projeção se o PostgreSQL estiver vazio.
        if hoteis:
            await colecao.delete_many(
                {"_id": {"$nin": ids_validos}}
            )
        else:
            print(
                "[Catalogo] PostgreSQL sem hotéis. "
                "Projeção MongoDB preservada."
            )

        print(
            f"[Catalogo] Reconstrução concluída: "
            f"{len(ids_validos)} hotéis sincronizados."
        )

    finally:
        db.close()


async def atualizar_catalogo(message: aio_pika.IncomingMessage):
    try:
        dados_evento = json.loads(message.body.decode("utf-8"))
        hotel_id = uuid.UUID(dados_evento["dados"]["hotel_id"])

        db: Session = SessionLocal()

        try:
            hotel = db.query(Hotel).filter(Hotel.id == hotel_id).first()

            mongo_db = get_mongo_db()
            colecao = mongo_db["catalogo_hoteis"]

            if hotel is None or not hotel.ativo:
                await colecao.delete_one({"_id": str(hotel_id)})
                print(f"[Catalogo] Hotel {hotel_id} removido da projeção.")
            else:
                documento = montar_documento_hotel(db, hotel)

                await colecao.replace_one(
                    {"_id": str(hotel_id)},
                    documento,
                    upsert=True,
                )

                print(f"[Catalogo] Hotel {hotel_id} atualizado no MongoDB.")

        finally:
            db.close()

        await message.ack()

    except (KeyError, ValueError, json.JSONDecodeError) as erro:
        print(f"[Catalogo] Evento inválido: {erro}")
        await message.reject(requeue=False)

    except Exception as erro:
        print(f"[Catalogo] Erro ao atualizar projeção: {erro}")
        await message.nack(requeue=True)


async def main():
    if "--reconstruir" in sys.argv:
        await reconstruir_catalogo()
        return

    print("[Catalogo] Reconstruindo catálogo inicial...")
    await reconstruir_catalogo()

    print("[Catalogo] Conectando ao RabbitMQ...")

    connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)

    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=10)

        fila = await channel.declare_queue(
            "catalogo.hoteis",
            durable=True,
        )

        print("[Catalogo] Aguardando eventos na fila 'catalogo.hoteis'...")

        await fila.consume(atualizar_catalogo)

        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
