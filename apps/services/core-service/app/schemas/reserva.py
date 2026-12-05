from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from app.models.reserva import TipoTarifa
from app.schemas.hotel import HotelResponseSchema
from app.services.precificacao import prazo_cancelamento_gratuito


class HospedeCreateSchema(BaseModel):
    nome: str = Field(min_length=3, max_length=100)
    cpf: str = Field(min_length=11, max_length=14)
    email: EmailStr
    telefone: str | None = Field(default=None, max_length=20)

    @field_validator("cpf")
    @classmethod
    def normalizar_cpf(cls, valor: str) -> str:
        digitos = "".join(caractere for caractere in valor if caractere.isdigit())
        if len(digitos) != 11:
            raise ValueError("O CPF deve conter exatamente 11 digitos.")
        return digitos


class HospedeResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    cpf: str
    email: EmailStr
    telefone: str | None = None


class QuartoCreateSchema(BaseModel):
    hotel_id: uuid.UUID
    numero: str = Field(min_length=1, max_length=10)
    tipo: str = Field(min_length=3, max_length=20)
    capacidade: int = Field(gt=0, le=10)
    max_adultos: int | None = Field(default=None, ge=1, le=10)
    max_criancas: int | None = Field(default=None, ge=0, le=10)
    preco_diaria: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    adultos_inclusos: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="Adultos cobertos pela diaria. Padrao: a capacidade do quarto.",
    )
    valor_adulto_extra: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        max_digits=10,
        decimal_places=2,
        description=(
            "Valor por noite de cada adulto alem dos inclusos. Criancas de 6 a 12 "
            "anos pagam 50% desse valor."
        ),
    )

    @model_validator(mode="after")
    def validar_adultos_inclusos(self):
        if self.adultos_inclusos is not None and self.adultos_inclusos > self.capacidade:
            raise ValueError("adultos_inclusos nao pode passar da capacidade do quarto.")
        return self


class QuartoResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    numero: str
    tipo: str
    capacidade: int
    max_adultos: int | None = None
    max_criancas: int | None = None
    preco_diaria: Decimal
    adultos_inclusos: int
    valor_adulto_extra: Decimal
    hotel: HotelResponseSchema


class ServicoSolicitadoSchema(BaseModel):
    servico_id: uuid.UUID
    quantidade: int = Field(default=1, ge=1, le=10)


class ReservaCreateSchema(BaseModel):
    # O valor e sempre calculado no servidor: campos extras (como valor_total)
    # sao rejeitados em vez de ignorados.
    model_config = ConfigDict(extra="forbid")

    # Sem hospede_id, a reserva e feita para o perfil do proprio usuario logado.
    hospede_id: uuid.UUID | None = None
    quarto_id: uuid.UUID
    check_in: date
    check_out: date
    adultos: int = Field(default=1, ge=1, le=10, description="A partir de 13 anos.")
    criancas: int = Field(
        default=0,
        ge=0,
        le=10,
        description="De 6 a 12 anos: pagam 50% da tarifa extra de adulto.",
    )
    bebes: int = Field(
        default=0, ge=0, le=10, description="Ate 5 anos: nao pagam."
    )
    berco: bool = Field(default=False, description="Exige pelo menos um bebe.")
    early_checkin: bool = Field(
        default=False, description="Acrescimo de 30% da diaria da primeira noite."
    )
    late_checkout: bool = Field(
        default=False, description="Acrescimo de 30% da diaria da ultima noite."
    )
    tipo_tarifa: Literal["reembolsavel", "nao_reembolsavel"] = Field(
        default="reembolsavel",
        description="A nao reembolsavel tem 10% de desconto na hospedagem.",
    )
    servicos: list[ServicoSolicitadoSchema] = Field(
        default_factory=list, max_length=10
    )

    @model_validator(mode="after")
    def validar_combinacoes(self):
        if self.berco and self.bebes == 0:
            raise ValueError("O berco so pode ser solicitado quando a reserva tem bebe.")
        ids = [servico.servico_id for servico in self.servicos]
        if len(ids) != len(set(ids)):
            raise ValueError(
                "Cada servico adicional deve aparecer uma vez; use a quantidade."
            )
        return self


class ReservaOrcamentoSchema(BaseModel):
    valor_total: Decimal
    detalhamento_preco: dict


class ReservaServicoResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    servico_id: uuid.UUID
    nome: str
    cobranca: str
    quantidade: int
    preco_unitario: Decimal
    valor_total: Decimal


class ReservaResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    check_in: date
    check_out: date
    adultos: int
    criancas: int
    bebes: int
    hospedes_quantidade: int
    berco: bool
    early_checkin: bool
    late_checkout: bool
    tipo_tarifa: str
    status: str
    motivo_recusa: str | None = None
    valor_total: Decimal
    detalhamento_preco: dict | None = None
    servicos: list[ReservaServicoResponseSchema] = []
    valor_multa: Decimal | None = None
    valor_reembolso: Decimal | None = None
    cancelada_em: datetime | None = None
    criada_em: datetime
    atualizada_em: datetime | None = None
    hospede: HospedeResponseSchema
    quarto: QuartoResponseSchema


    @computed_field
    @property
    def data_limite_cancelamento(self) -> datetime | None:
        if self.tipo_tarifa == TipoTarifa.REEMBOLSAVEL:
            return prazo_cancelamento_gratuito(self.check_in)
        return None

class HistoricoReservaSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status_anterior: str | None = None
    status_novo: str
    evento: str | None = None
    detalhe: str | None = None
    criado_em: datetime


class ReservaStatusSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    motivo_recusa: str | None = None
    valor_total: Decimal
    atualizada_em: datetime | None = None
    historico: list[HistoricoReservaSchema]


class AvaliacaoCreateSchema(BaseModel):
    nota: int = Field(ge=1, le=5)
    comentario: str | None = Field(default=None, max_length=1000)


class AvaliacaoResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reserva_id: uuid.UUID
    nota: int
    comentario: str | None = None
    criada_em: datetime


class AvaliacaoPublicaSchema(BaseModel):
    """Avaliacao exibida na pagina do hotel: so o primeiro nome e a inicial."""

    autor: str
    nota: int
    comentario: str | None = None
    criada_em: datetime


class AvaliacoesDoHotelSchema(BaseModel):
    hotel_id: uuid.UUID
    media: float | None = Field(description="Media das notas; nula sem avaliacoes.")
    total: int
    avaliacoes: list[AvaliacaoPublicaSchema]


class CancelamentoPreviaSchema(BaseModel):
    """O que aconteceria se a reserva fosse cancelada agora."""

    reserva_id: uuid.UUID
    pode_cancelar: bool
    motivo: str | None = Field(
        default=None, description="Por que nao pode cancelar, quando for o caso."
    )
    tipo_tarifa: str
    valor_multa: Decimal
    valor_reembolso: Decimal
    cancelamento_gratuito_ate: datetime | None = None
