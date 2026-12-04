import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.reserva import agora_utc
from app.models.tutorial import Base


class TokenRedefinicaoSenha(Base):
    """Link de "esqueci minha senha".

    Guarda so o hash SHA-256 do token: quem le o banco nao consegue usar o link.
    Os horarios ficam em UTC.
    """

    __tablename__ = "tokens_redefinicao_senha"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_tokens_redefinicao_senha_token_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=agora_utc
    )
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usado_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
