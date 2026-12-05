import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.hotel import Hotel
from app.models.reserva import agora_utc
from app.models.tutorial import Base


class Favorito(Base):
    """Hotel que o usuario guardou para consultar depois."""

    __tablename__ = "favoritos"
    __table_args__ = (
        UniqueConstraint("usuario_id", "hotel_id", name="uq_favoritos_usuario_hotel"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hoteis.id", ondelete="CASCADE"), nullable=False, index=True
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=agora_utc
    )

    hotel: Mapped[Hotel] = relationship()
