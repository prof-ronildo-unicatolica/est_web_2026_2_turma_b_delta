import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.database import get_db
from app.schemas.hotel import HotelCreateSchema, HotelResponseSchema
from app.schemas.reserva import AvaliacoesDoHotelSchema
from app.services.avaliacao_publica_service import AvaliacaoPublicaService
from app.services.busca_hotel_service import BuscaHotelService
from app.services.hotel_service import CidadeNaoEncontradaError, HotelService
from app.services.reserva_service import PeriodoInvalidoError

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


# A edicao do hotel (PATCH /hoteis/{hotel_id}) fica em catalogo.py, junto com
# o resto da administracao do catalogo, e tambem avisa a busca.
@router.get("/busca")
async def buscar_hoteis(
    cidade: str = Query(..., min_length=1),
    check_in: date = Query(...),
    check_out: date = Query(...),
    adultos: int = Query(default=1, ge=1),
    criancas: int = Query(default=0, ge=0),
    estrelas: int | None = Query(default=None, ge=1, le=5),
    incluir_ocupados: bool = Query(default=False),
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
            incluir_ocupados=incluir_ocupados,
        )
    except (PeriodoInvalidoError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error


@router.get(
    "/{hotel_id}/avaliacoes",
    response_model=AvaliacoesDoHotelSchema,
    summary="Avaliacoes publicas do hotel (as mais recentes primeiro)",
)
def listar_avaliacoes_do_hotel(
    hotel_id: uuid.UUID,
    limite: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return AvaliacaoPublicaService(db).do_hotel(hotel_id, limite)
