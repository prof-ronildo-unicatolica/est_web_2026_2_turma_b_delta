from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    false,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.hotel import Hotel
from app.models.tutorial import Base


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


class StatusReserva:
    PENDENTE = "pendente"
    EM_FILA = "em_fila"
    PROCESSANDO = "processando"
    CONFIRMADA = "confirmada"
    RECUSADA = "recusada"
    CANCELADA = "cancelada"
    CONCLUIDA = "concluida"

    TODOS = (
        PENDENTE,
        EM_FILA,
        PROCESSANDO,
        CONFIRMADA,
        RECUSADA,
        CANCELADA,
        CONCLUIDA,
    )
    # Esperando o worker: ainda nao seguram o quarto.
    AGUARDANDO = (PENDENTE, EM_FILA)
    # Seguram o quarto. No PostgreSQL, a restricao EXCLUDE da migracao 005
    # impede duas reservas nesses status no mesmo quarto com periodos sobrepostos.
    OCUPAM_QUARTO = (PROCESSANDO, CONFIRMADA)
    ATIVAS = AGUARDANDO + OCUPAM_QUARTO
    JA_PROCESSADAS = (CONFIRMADA, RECUSADA, CANCELADA, CONCLUIDA)


class TipoTarifa:
    REEMBOLSAVEL = "reembolsavel"
    NAO_REEMBOLSAVEL = "nao_reembolsavel"

    TODOS = (REEMBOLSAVEL, NAO_REEMBOLSAVEL)


class MotivoRecusa:
    SEM_VAGA = "sem_vaga"
    PAGAMENTO_RECUSADO = "pagamento_recusado"
    PAGAMENTO_INDISPONIVEL = "pagamento_indisponivel"
    ERRO_PROCESSAMENTO = "erro_processamento"


class CobrancaServico:
    POR_ESTADIA = "por_estadia"
    POR_NOITE = "por_noite"

    TODOS = (POR_ESTADIA, POR_NOITE)


class EventoAuditoria:
    RESERVA_SOLICITADA = "RESERVA_SOLICITADA"
    RESERVA_EM_FILA = "RESERVA_EM_FILA"
    PAGAMENTO_APROVADO = "PAGAMENTO_APROVADO"
    RESERVA_CANCELADA = "RESERVA_CANCELADA"

    OFICIAIS = (
        RESERVA_SOLICITADA,
        RESERVA_EM_FILA,
        PAGAMENTO_APROVADO,
        RESERVA_CANCELADA,
    )


class Hospede(Base):
    __tablename__ = "hospedes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
        index=True,
    )
    nome: Mapped[str] = mapped_column(String(100), nullable=False)
    cpf: Mapped[str] = mapped_column(String(11), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    telefone: Mapped[str | None] = mapped_column(String(20), nullable=True)

    reservas: Mapped[list[Reserva]] = relationship(
        back_populates="hospede", cascade="all, delete-orphan"
    )


class Quarto(Base):
    __tablename__ = "quartos"
    __table_args__ = (
        UniqueConstraint("hotel_id", "numero", name="uq_quartos_hotel_numero"),
        CheckConstraint("capacidade > 0", name="ck_quartos_capacidade_positiva"),
        CheckConstraint("max_adultos BETWEEN 1 AND capacidade", name="ck_quartos_max_adultos"),
        CheckConstraint("max_criancas BETWEEN 0 AND capacidade", name="ck_quartos_max_criancas"),
        CheckConstraint("preco_diaria > 0", name="ck_quartos_preco_positivo"),
        CheckConstraint(
            "adultos_inclusos BETWEEN 1 AND capacidade",
            name="ck_quartos_adultos_inclusos_validos",
        ),
        CheckConstraint(
            "valor_adulto_extra >= 0", name="ck_quartos_adulto_extra_nao_negativo"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hoteis.id", ondelete="CASCADE"), nullable=False, index=True
    )
    numero: Mapped[str] = mapped_column(String(10), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    capacidade: Mapped[int] = mapped_column(Integer, nullable=False)
    max_adultos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_criancas: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preco_diaria: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # Adultos cobertos pela diaria; cada adulto alem deles paga valor_adulto_extra
    # por noite, e cada crianca de 6 a 12 anos paga metade desse valor.
    adultos_inclusos: Mapped[int] = mapped_column(Integer, nullable=False)
    valor_adulto_extra: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0"), server_default="0"
    )

    hotel: Mapped[Hotel] = relationship()
    reservas: Mapped[list[Reserva]] = relationship(
        back_populates="quarto", cascade="all, delete-orphan"
    )


class Temporada(Base):
    __tablename__ = "temporadas"
    __table_args__ = (
        CheckConstraint("data_fim >= data_inicio", name="ck_temporadas_periodo_valido"),
        CheckConstraint("multiplicador > 0", name="ck_temporadas_multiplicador_positivo"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(60), nullable=False)
    # Sem hotel, vale para a rede toda; a temporada do proprio hotel tem prioridade.
    hotel_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hoteis.id", ondelete="CASCADE"), nullable=True, index=True
    )
    data_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    data_fim: Mapped[date] = mapped_column(Date, nullable=False)
    multiplicador: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)


class ServicoAdicional(Base):
    __tablename__ = "servicos_adicionais"
    __table_args__ = (
        CheckConstraint("preco >= 0", name="ck_servicos_adicionais_preco_nao_negativo"),
        CheckConstraint(
            "cobranca IN ('por_estadia', 'por_noite')",
            name="ck_servicos_adicionais_cobranca_valida",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    preco: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    cobranca: Mapped[str] = mapped_column(String(20), nullable=False)
    ativo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )


class ReservaServico(Base):
    __tablename__ = "reserva_servicos"
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="ck_reserva_servicos_quantidade_positiva"),
    )

    reserva_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reservas.id", ondelete="CASCADE"), primary_key=True
    )
    servico_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("servicos_adicionais.id", ondelete="RESTRICT"), primary_key=True
    )
    # Copia do catalogo no momento da reserva: mudar o preco depois nao muda a reserva.
    nome: Mapped[str] = mapped_column(String(60), nullable=False)
    cobranca: Mapped[str] = mapped_column(String(20), nullable=False)
    quantidade: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    preco_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    valor_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class Reserva(Base):
    __tablename__ = "reservas"
    __table_args__ = (
        CheckConstraint("check_out > check_in", name="ck_reservas_periodo_valido"),
        CheckConstraint(
            "hospedes_quantidade > 0", name="ck_reservas_hospedes_positivo"
        ),
        CheckConstraint("adultos > 0", name="ck_reservas_adultos_positivo"),
        CheckConstraint(
            "criancas >= 0 AND bebes >= 0",
            name="ck_reservas_criancas_bebes_nao_negativos",
        ),
        CheckConstraint("NOT berco OR bebes > 0", name="ck_reservas_berco_exige_bebe"),
        CheckConstraint(
            "tipo_tarifa IN ('reembolsavel', 'nao_reembolsavel')",
            name="ck_reservas_tipo_tarifa_valido",
        ),
        CheckConstraint(
            "status IN ('pendente', 'em_fila', 'processando', 'confirmada', "
            "'recusada', 'cancelada', 'concluida')",
            name="ck_reservas_status_valido",
        ),
        UniqueConstraint(
            "hospede_id",
            "chave_idempotencia",
            name="uq_reservas_hospede_chave_idempotencia",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    hospede_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hospedes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quarto_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quartos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    check_in: Mapped[date] = mapped_column(Date, nullable=False)
    check_out: Mapped[date] = mapped_column(Date, nullable=False)
    adultos: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    criancas: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    bebes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Total de pessoas (adultos + criancas + bebes), mantido para compatibilidade.
    hospedes_quantidade: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    berco: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    early_checkin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    late_checkout: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    tipo_tarifa: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=TipoTarifa.REEMBOLSAVEL,
        server_default=TipoTarifa.REEMBOLSAVEL,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=StatusReserva.PENDENTE, index=True
    )
    motivo_recusa: Mapped[str | None] = mapped_column(String(40), nullable=True)
    valor_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    detalhamento_preco: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    chave_idempotencia: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pagamento_referencia: Mapped[str | None] = mapped_column(String(64), nullable=True)
    valor_multa: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    valor_reembolso: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    cancelada_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    criada_em: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    atualizada_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, onupdate=agora_utc
    )

    hospede: Mapped[Hospede] = relationship(back_populates="reservas")
    quarto: Mapped[Quarto] = relationship(back_populates="reservas")
    servicos: Mapped[list[ReservaServico]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    historico: Mapped[list[HistoricoReserva]] = relationship(
        cascade="all, delete-orphan", order_by="HistoricoReserva.id"
    )
    avaliacao: Mapped[Avaliacao | None] = relationship(
        back_populates="reserva", cascade="all, delete-orphan"
    )


class HistoricoReserva(Base):
    __tablename__ = "historico_reservas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reserva_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reservas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status_anterior: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status_novo: Mapped[str] = mapped_column(String(20), nullable=False)
    evento: Mapped[str | None] = mapped_column(String(40), nullable=True)
    detalhe: Mapped[str | None] = mapped_column(String(255), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=agora_utc
    )


class Avaliacao(Base):
    __tablename__ = "avaliacoes"
    __table_args__ = (
        UniqueConstraint("reserva_id", name="uq_avaliacoes_reserva"),
        CheckConstraint("nota BETWEEN 1 AND 5", name="ck_avaliacoes_nota_1_a_5"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    reserva_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reservas.id", ondelete="CASCADE"), nullable=False
    )
    hospede_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hospedes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nota: Mapped[int] = mapped_column(Integer, nullable=False)
    comentario: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    criada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=agora_utc
    )

    reserva: Mapped[Reserva] = relationship(back_populates="avaliacao")
