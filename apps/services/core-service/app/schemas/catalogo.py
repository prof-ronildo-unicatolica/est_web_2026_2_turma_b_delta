"""Schemas da administracao do catalogo (Frente 2)."""

import uuid
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.schemas.hotel import ComodidadeResponseSchema, NomeLimpo


class ComodidadeCreateSchema(BaseModel):
    nome: NomeLimpo = Field(min_length=1, max_length=60)


class HotelComodidadesSchema(BaseModel):
    comodidade_ids: list[uuid.UUID] = Field(default_factory=list)


def _rejeitar_nulos(modelo: BaseModel, campos: tuple[str, ...]) -> None:
    """Na edicao parcial, campo obrigatorio pode ser omitido, mas nao nulo."""
    for campo in campos:
        if campo in modelo.model_fields_set and getattr(modelo, campo) is None:
            raise ValueError(f"{campo} nao pode ser nulo")


class HotelUpdateSchema(BaseModel):
    """Edicao parcial: so os campos enviados sao alterados."""

    nome: NomeLimpo | None = Field(default=None, min_length=1, max_length=100)
    cidade_id: uuid.UUID | None = None
    estrelas: int | None = Field(default=None, ge=1, le=5)
    endereco: str | None = Field(default=None, max_length=200)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    descricao: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _obrigatorios_nao_nulos(self):
        _rejeitar_nulos(self, ("nome", "cidade_id"))
        return self


__all__ = [
    "ComodidadeCreateSchema",
    "ComodidadeResponseSchema",
    "HotelComodidadesSchema",
    "HotelUpdateSchema",
]
