from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TemporadaCreateSchema(BaseModel):
    nome: str = Field(min_length=3, max_length=60)
    hotel_id: uuid.UUID | None = Field(
        default=None, description="Sem hotel, a temporada vale para a rede toda."
    )
    data_inicio: date
    data_fim: date = Field(description="Ultima noite da temporada (inclusive).")
    multiplicador: Decimal = Field(
        gt=0,
        le=5,
        max_digits=4,
        decimal_places=2,
        description="Ex.: 1.50 na alta temporada, 0.80 na baixa.",
    )

    @model_validator(mode="after")
    def validar_periodo(self):
        if self.data_fim < self.data_inicio:
            raise ValueError("data_fim nao pode ser anterior a data_inicio.")
        return self


class TemporadaResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    hotel_id: uuid.UUID | None = None
    data_inicio: date
    data_fim: date
    multiplicador: Decimal


class ServicoAdicionalCreateSchema(BaseModel):
    nome: str = Field(min_length=3, max_length=60)
    preco: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    cobranca: Literal["por_estadia", "por_noite"] = "por_estadia"


class ServicoAdicionalResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    preco: Decimal
    cobranca: str
    ativo: bool


class DiaCalendarioSchema(BaseModel):
    data: date
    disponivel: bool
    motivo: Literal["ocupado", "passado", "fora_do_periodo"] | None = None
    preco: Decimal | None = Field(
        default=None, description="Diaria do dia com a temporada aplicada."
    )
    temporada: str | None = None


class CalendarioQuartoSchema(BaseModel):
    quarto_id: uuid.UUID
    adultos_inclusos: int
    dias: list[DiaCalendarioSchema]
