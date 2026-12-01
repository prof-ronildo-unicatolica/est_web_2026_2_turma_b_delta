import uuid
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


def _nome_sem_espacos(valor: str) -> str:
    valor = valor.strip()
    if not valor:
        raise ValueError("o nome nao pode ficar vazio")
    return valor


NomeLimpo = Annotated[str, AfterValidator(_nome_sem_espacos)]


class CidadeCreateSchema(BaseModel):
    nome: NomeLimpo = Field(min_length=1, max_length=100)
    uf: str | None = None
    limite_geojson: dict | None = None

    @field_validator("uf")
    @classmethod
    def _uf_maiuscula(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if len(valor) != 2 or not valor.isalpha():
            raise ValueError("uf deve ter duas letras, ex.: CE")
        return valor

    @field_validator("limite_geojson")
    @classmethod
    def _geojson_poligono(cls, valor: dict | None) -> dict | None:
        if valor is None:
            return None
        if valor.get("type") not in ("Polygon", "MultiPolygon"):
            raise ValueError("limite_geojson deve ser Polygon ou MultiPolygon")
        if not isinstance(valor.get("coordinates"), list):
            raise ValueError("limite_geojson precisa de coordinates")
        return valor


class CidadeResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    uf: str | None = None


class ComodidadeResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str


class HotelCreateSchema(BaseModel):
    nome: NomeLimpo = Field(min_length=1, max_length=100)
    cidade_id: uuid.UUID
    estrelas: int | None = Field(default=None, ge=1, le=5)
    endereco: str | None = Field(default=None, max_length=200)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    descricao: str | None = Field(default=None, max_length=2000)


class HotelUpdateSchema(BaseModel):
    nome: NomeLimpo | None = Field(default=None, min_length=1, max_length=100)
    cidade_id: uuid.UUID | None = None
    estrelas: int | None = Field(default=None, ge=1, le=5)
    endereco: str | None = Field(default=None, max_length=200)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    descricao: str | None = Field(default=None, max_length=2000)
    ativo: bool | None = None


class HotelResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    cidade: CidadeResponseSchema
    estrelas: int | None = None
    endereco: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    descricao: str | None = None
    comodidades: list[ComodidadeResponseSchema] = Field(default_factory=list)
    ativo: bool = True


class CidadeComHoteisSchema(CidadeResponseSchema):
    hoteis: list[HotelResponseSchema] = Field(default_factory=list)
