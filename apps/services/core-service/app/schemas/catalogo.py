"""Schemas da administracao do catalogo (Frente 2)."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.hotel import (
    CidadeCreateSchema,
    ComodidadeResponseSchema,
    NomeLimpo,
)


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
    ativo: bool | None = Field(
        default=None,
        description="Envie false para tirar o hotel da busca sem apagar o cadastro.",
    )

    @model_validator(mode="after")
    def _obrigatorios_nao_nulos(self):
        _rejeitar_nulos(self, ("nome", "cidade_id", "ativo"))
        return self


# --- edicao das demais entidades do catalogo ---------------------------------


class CidadeUpdateSchema(BaseModel):
    nome: NomeLimpo | None = Field(default=None, min_length=1, max_length=100)
    uf: str | None = None
    limite_geojson: dict | None = None

    @model_validator(mode="after")
    def _validar(self):
        _rejeitar_nulos(self, ("nome",))
        # Reaproveita as mesmas regras do cadastro (UF com 2 letras, GeoJSON
        # Polygon/MultiPolygon).
        if self.uf is not None:
            self.uf = CidadeCreateSchema._uf_maiuscula(self.uf)
        if self.limite_geojson is not None:
            CidadeCreateSchema._geojson_poligono(self.limite_geojson)
        return self


class QuartoUpdateSchema(BaseModel):
    numero: str | None = Field(default=None, min_length=1, max_length=10)
    tipo: str | None = Field(default=None, min_length=3, max_length=20)
    capacidade: int | None = Field(default=None, gt=0, le=10)
    max_adultos: int | None = Field(default=None, ge=1, le=10)
    max_criancas: int | None = Field(default=None, ge=0, le=10)
    preco_diaria: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    adultos_inclusos: int | None = Field(default=None, ge=1, le=10)
    valor_adulto_extra: Decimal | None = Field(
        default=None, ge=0, max_digits=10, decimal_places=2
    )

    @model_validator(mode="after")
    def _obrigatorios_nao_nulos(self):
        _rejeitar_nulos(
            self,
            (
                "numero",
                "tipo",
                "capacidade",
                "preco_diaria",
                "adultos_inclusos",
                "valor_adulto_extra",
            ),
        )
        return self


class TemporadaUpdateSchema(BaseModel):
    nome: NomeLimpo | None = Field(default=None, min_length=3, max_length=60)
    data_inicio: date | None = None
    data_fim: date | None = None
    multiplicador: Decimal | None = Field(
        default=None, gt=0, le=5, max_digits=4, decimal_places=2
    )

    @model_validator(mode="after")
    def _obrigatorios_nao_nulos(self):
        _rejeitar_nulos(self, ("nome", "data_inicio", "data_fim", "multiplicador"))
        return self


class ServicoAdicionalUpdateSchema(BaseModel):
    nome: NomeLimpo | None = Field(default=None, min_length=3, max_length=60)
    preco: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    cobranca: Literal["por_estadia", "por_noite"] | None = None
    ativo: bool | None = Field(
        default=None, description="Envie true para reativar um servico desativado."
    )

    @model_validator(mode="after")
    def _obrigatorios_nao_nulos(self):
        _rejeitar_nulos(self, ("nome", "preco", "cobranca", "ativo"))
        return self


__all__ = [
    "CidadeUpdateSchema",
    "ComodidadeCreateSchema",
    "ComodidadeResponseSchema",
    "HotelComodidadesSchema",
    "HotelUpdateSchema",
    "QuartoUpdateSchema",
    "ServicoAdicionalUpdateSchema",
    "TemporadaUpdateSchema",
]
