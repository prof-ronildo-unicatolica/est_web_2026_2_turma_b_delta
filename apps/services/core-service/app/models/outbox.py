import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.reserva import agora_utc
from app.models.tutorial import Base


class MensagemOutbox(Base):
    """Mensagem gravada na mesma transacao da mudanca de estado e publicada depois.

    Se o RabbitMQ estiver fora do ar, a mensagem continua aqui e e reenviada;
    o mensagem_id vai junto para os consumidores descartarem duplicatas.
    """

    __tablename__ = "mensagens_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mensagem_id: Mapped[uuid.UUID] = mapped_column(
        unique=True, nullable=False, default=uuid.uuid4
    )
    fila: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    criada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=agora_utc
    )
    publicada_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    tentativas: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    ultimo_erro: Mapped[str | None] = mapped_column(String(500), nullable=True)
