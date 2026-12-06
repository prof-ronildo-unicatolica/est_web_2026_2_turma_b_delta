import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.reserva import agora_utc
from app.models.tutorial import Base


class Foto(Base):
    """Foto de um hotel (sem quarto_id) ou de um dos quartos dele.

    Os bytes ficam no MongoDB, no GridFS; aqui ficam o dono, a ordem e o
    tamanho. A foto de ordem 0 e a capa do album.
    """

    __tablename__ = "fotos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Foto de quarto tambem guarda o hotel: a busca pega tudo numa consulta.
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hoteis.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quarto_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("quartos.id", ondelete="CASCADE"), nullable=True, index=True
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False)
    largura: Mapped[int] = mapped_column(Integer, nullable=False)
    altura: Mapped[int] = mapped_column(Integer, nullable=False)
    # Ids no GridFS da foto reduzida e da miniatura.
    arquivo_id: Mapped[str] = mapped_column(String(64), nullable=False)
    miniatura_id: Mapped[str] = mapped_column(String(64), nullable=False)
    criada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=agora_utc
    )
