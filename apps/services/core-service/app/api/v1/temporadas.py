from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.database import get_db
from app.schemas.tarifa import TemporadaCreateSchema, TemporadaResponseSchema
from app.services.tarifa_service import TemporadaService

router = APIRouter(prefix="/temporadas", tags=["Temporadas"])


@router.post(
    "", response_model=TemporadaResponseSchema, status_code=status.HTTP_201_CREATED
)
def criar_temporada(
    payload: TemporadaCreateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return TemporadaService(db).criar(
        nome=payload.nome,
        data_inicio=payload.data_inicio,
        data_fim=payload.data_fim,
        multiplicador=payload.multiplicador,
        hotel_id=payload.hotel_id,
    )


@router.get("", response_model=list[TemporadaResponseSchema])
def listar_temporadas(
    hotel_id: uuid.UUID | None = Query(
        default=None, description="Temporadas do hotel e as da rede toda."
    ),
    db: Session = Depends(get_db),
):
    return TemporadaService(db).listar(hotel_id=hotel_id)


@router.delete("/{temporada_id}", status_code=status.HTTP_204_NO_CONTENT)
def remover_temporada(
    temporada_id: uuid.UUID,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    TemporadaService(db).remover(temporada_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
