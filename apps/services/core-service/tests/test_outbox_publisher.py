import asyncio
import json
import uuid
from sqlalchemy.orm import sessionmaker

from app.models.outbox import OutboxEvento
from app.workers import outbox_publisher


class ExchangeFake:
    def __init__(self):
        self.mensagens = []

    async def publish(self, mensagem, routing_key, mandatory):
        self.mensagens.append({
            "body": json.loads(mensagem.body.decode("utf-8")),
            "routing_key": routing_key,
            "mandatory": mandatory,
            "persistent": mensagem.delivery_mode,
        })


class CanalFake:
    def __init__(self):
        self.default_exchange = ExchangeFake()


def test_publica_evento_outbox(db_session, monkeypatch):
    fabrica = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(outbox_publisher, "SessionLocal", fabrica)

    evento = OutboxEvento(
        tipo_evento="catalogo.hotel.atualizar",
        agregado_id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
        dados={"hotel_id": "11111111-1111-4111-8111-111111111111"},
    )
    db_session.add(evento)
    db_session.commit()
    evento_id = evento.id

    canal = CanalFake()
    quantidade = asyncio.run(outbox_publisher.publicar_lote(canal))

    assert quantidade == 1
    assert len(canal.default_exchange.mensagens) == 1

    mensagem = canal.default_exchange.mensagens[0]
    assert mensagem["routing_key"] == "catalogo.hoteis"
    assert mensagem["mandatory"] is True
    assert mensagem["body"]["tipo_evento"] == "catalogo.hotel.atualizar"
    assert mensagem["body"]["dados"]["hotel_id"] == str(evento_id) or (
        mensagem["body"]["dados"]["hotel_id"]
        == "11111111-1111-4111-8111-111111111111"
    )

    db_session.expire_all()
    evento_atualizado = db_session.query(OutboxEvento).filter_by(
        id=evento_id
    ).one()

    assert evento_atualizado.publicado_em is not None
    assert evento_atualizado.tentativas == 0
    assert evento_atualizado.ultimo_erro is None
