import uuid
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.tutorial import Base

# Tabela de associacao N:N entre hoteis e comodidades.
hotel_comodidades = Table(
    "hotel_comodidades",
    Base.metadata,
    Column(
        "hotel_id",
        ForeignKey("hoteis.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "comodidade_id",
        ForeignKey("comodidades.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Cidade(Base):
    __tablename__ = "cidades"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    uf: Mapped[str | None] = mapped_column(String(2), nullable=True)
    # Limite territorial no formato GeoJSON (Polygon/MultiPolygon).
    limite_geojson: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    hoteis: Mapped[list["Hotel"]] = relationship(
        back_populates="cidade", cascade="all, delete-orphan"
    )


class Comodidade(Base):
    __tablename__ = "comodidades"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)

    hoteis: Mapped[list["Hotel"]] = relationship(
        secondary=hotel_comodidades, back_populates="comodidades"
    )


class Hotel(Base):
    __tablename__ = "hoteis"
    __table_args__ = (
        CheckConstraint(
            "estrelas IS NULL OR (estrelas BETWEEN 1 AND 5)",
            name="ck_hoteis_estrelas_1_a_5",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude BETWEEN -90 AND 90)",
            name="ck_hoteis_latitude_valida",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude BETWEEN -180 AND 180)",
            name="ck_hoteis_longitude_valida",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(100), nullable=False)
    cidade_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cidades.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    estrelas: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    endereco: Mapped[str | None] = mapped_column(String(200), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    ativo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    cidade: Mapped["Cidade"] = relationship(back_populates="hoteis")
    comodidades: Mapped[list["Comodidade"]] = relationship(
        secondary=hotel_comodidades, back_populates="hoteis"
    )
