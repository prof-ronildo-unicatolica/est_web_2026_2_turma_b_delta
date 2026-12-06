import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.reserva import agora_utc
from app.models.tutorial import Base


class NotificacaoEnviada(Base):
    """Aviso por e-mail ja enviado.

    O RabbitMQ pode entregar a mesma mensagem mais de uma vez; o evento_id
    unico impede que o hospede receba o mesmo e-mail duas vezes.
    """

    __tablename__ = "notificacoes_enviadas"
    __table_args__ = (
        UniqueConstraint("evento_id", name="uq_notificacoes_enviadas_evento_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evento_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    tipo: Mapped[str] = mapped_column(String(40), nullable=False)
    destinatario: Mapped[str] = mapped_column(String(100), nullable=False)
    assunto: Mapped[str] = mapped_column(String(200), nullable=False)
    enviado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=agora_utc
    )
