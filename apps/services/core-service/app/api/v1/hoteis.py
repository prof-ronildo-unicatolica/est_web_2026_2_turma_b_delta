import uuid

from datetime import date

from app.services.busca_hotel_service import BuscaHotelService
from app.services.reserva_service import PeriodoInvalidoError
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.database import get_db
from app.schemas.hotel import HotelCreateSchema, HotelResponseSchema, HotelUpdateSchema
from app.services.hotel_service import (
    CidadeNaoEncontradaError,
    HotelNaoEncontradoError,
    HotelService,
)

router = APIRouter(prefix="/hoteis", tags=["Hoteis"])


@router.post(
    "",
    response_model=HotelResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
def criar_hotel(
    payload: HotelCreateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    try:
        return HotelService(db).criar(**payload.model_dump())
    except CidadeNaoEncontradaError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error


@router.get("", response_model=list[HotelResponseSchema])
def listar_hoteis(
    cidade_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        return HotelService(db).listar(cidade_id=cidade_id)
    except CidadeNaoEncontradaError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error
@router.get("/busca")
async def buscar_hoteis(
    cidade: str = Query(..., min_length=1),
    check_in: date = Query(...),
    check_out: date = Query(...),
    adultos: int = Query(default=1, ge=1),
    criancas: int = Query(default=0, ge=0),
    estrelas: int | None = Query(default=None, ge=1, le=5),
    db: Session = Depends(get_db),
):
    try:
        return await BuscaHotelService(db).buscar(
            cidade=cidade,
            check_in=check_in,
            check_out=check_out,
            adultos=adultos,
            criancas=criancas,
            estrelas=estrelas,
        )
    except (PeriodoInvalidoError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
@router.patch("/{hotel_id}", response_model=HotelResponseSchema)
def atualizar_hotel(
    hotel_id: uuid.UUID,
    payload: HotelUpdateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    try:
        dados = payload.model_dump(exclude_unset=True)
        return HotelService(db).atualizar(hotel_id, dados)
    except HotelNaoEncontradoError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error
    except CidadeNaoEncontradaError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
