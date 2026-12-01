import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.tutorial import Base


class OutboxEvento(Base):
    __tablename__ = "outbox_eventos"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )
    tipo_evento: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    agregado_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
        index=True,
    )
    dados: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )
    publicado_em: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )
    tentativas: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    ultimo_erro: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
