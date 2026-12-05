import uuid
from datetime import date, datetime

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.reserva import Quarto, agora_utc
from app.models.tutorial import Base


class InscricaoFilaEspera(Base):
    __tablename__ = "fila_espera"
    __table_args__ = (
        UniqueConstraint(
            "usuario_id",
            "quarto_id",
            "check_in",
            "check_out",
            name="uq_fila_espera_usuario_quarto_periodo",
        ),
        Index("ix_fila_espera_quarto_notificado", "quarto_id", "notificado_em"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    quarto_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quartos.id", ondelete="CASCADE"), nullable=False
    )
    check_in: Mapped[date]
    check_out: Mapped[date]
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=agora_utc
    )
    notificado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quarto: Mapped[Quarto] = relationship()
