import uuid

from pydantic import BaseModel, ConfigDict, Field


class FotoResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ordem: int = Field(description="Posicao no album; a 0 e a capa.")
    largura: int
    altura: int


class FotoPosicaoSchema(BaseModel):
    posicao: int = Field(
        ge=0,
        description="Nova posicao no album; 0 vira a capa. Alem do fim, vai para o fim.",
    )
