"""Rotas de administracao do catalogo (Frente 2).

Leitura e publica; criar, editar e remover exige administrador.
"""

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.database import get_db
from app.schemas.catalogo import (
    ComodidadeCreateSchema,
    ComodidadeResponseSchema,
    HotelComodidadesSchema,
    HotelUpdateSchema,
)
from app.schemas.hotel import HotelResponseSchema
from app.services.catalogo_service import CatalogoService

router = APIRouter(tags=["Catalogo"])

SEM_CONTEUDO = {"status_code": status.HTTP_204_NO_CONTENT, "response_class": Response}


# --- comodidades ---------------------------------------------------------


@router.post(
    "/comodidades",
    response_model=ComodidadeResponseSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Cria uma comodidade (admin)",
)
def criar_comodidade(
    payload: ComodidadeCreateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return CatalogoService(db).criar_comodidade(payload.nome)


@router.get(
    "/comodidades",
    response_model=list[ComodidadeResponseSchema],
    summary="Lista as comodidades",
)
def listar_comodidades(db: Session = Depends(get_db)):
    return CatalogoService(db).listar_comodidades()


@router.delete(
    "/comodidades/{comodidade_id}",
    summary="Remove uma comodidade (admin)",
    **SEM_CONTEUDO,
)
def remover_comodidade(
    comodidade_id: uuid.UUID,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    CatalogoService(db).remover_comodidade(comodidade_id)


# --- hotel ---------------------------------------------------------------


@router.get(
    "/hoteis/{hotel_id}",
    response_model=HotelResponseSchema,
    summary="Detalhes de um hotel",
)
def buscar_hotel(hotel_id: uuid.UUID, db: Session = Depends(get_db)):
    return CatalogoService(db).buscar_hotel(hotel_id)


@router.patch(
    "/hoteis/{hotel_id}",
    response_model=HotelResponseSchema,
    summary="Edita um hotel (admin)",
)
def atualizar_hotel(
    hotel_id: uuid.UUID,
    payload: HotelUpdateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return CatalogoService(db).atualizar_hotel(
        hotel_id, payload.model_dump(exclude_unset=True)
    )


@router.delete("/hoteis/{hotel_id}", summary="Remove um hotel (admin)", **SEM_CONTEUDO)
def remover_hotel(
    hotel_id: uuid.UUID,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    CatalogoService(db).remover_hotel(hotel_id)


@router.put(
    "/hoteis/{hotel_id}/comodidades",
    response_model=HotelResponseSchema,
    summary="Define as comodidades de um hotel (admin)",
)
def definir_comodidades(
    hotel_id: uuid.UUID,
    payload: HotelComodidadesSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return CatalogoService(db).definir_comodidades_do_hotel(
        hotel_id, payload.comodidade_ids
    )
