"""Rotas de administracao do catalogo (Frente 2).

Leitura e publica; criar, editar e remover exige administrador.
"""

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.armazenamento_fotos import get_armazenamento_fotos
from app.core.database import get_db
from app.schemas.catalogo import (
    CidadeUpdateSchema,
    ComodidadeCreateSchema,
    ComodidadeResponseSchema,
    HotelComodidadesSchema,
    HotelUpdateSchema,
    QuartoUpdateSchema,
    ServicoAdicionalUpdateSchema,
    TemporadaUpdateSchema,
)
from app.schemas.hotel import CidadeResponseSchema, HotelResponseSchema
from app.schemas.reserva import QuartoResponseSchema
from app.schemas.tarifa import ServicoAdicionalResponseSchema, TemporadaResponseSchema
from app.services.catalogo_service import CatalogoService
from app.services.foto_service import FotoService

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
    armazenamento=Depends(get_armazenamento_fotos),
    _admin=Depends(get_current_admin),
):
    fotos = FotoService(db, armazenamento)
    arquivos = fotos.arquivos_do_hotel(hotel_id)
    CatalogoService(db).remover_hotel(hotel_id)
    # As fotos saem do PostgreSQL em cascata com o hotel; os arquivos, aqui.
    fotos.apagar_arquivos(arquivos)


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


# --- cidades -------------------------------------------------------------


@router.patch(
    "/cidades/{cidade_id}",
    response_model=CidadeResponseSchema,
    summary="Edita uma cidade (admin)",
)
def atualizar_cidade(
    cidade_id: uuid.UUID,
    payload: CidadeUpdateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return CatalogoService(db).atualizar_cidade(
        cidade_id, payload.model_dump(exclude_unset=True)
    )


@router.delete(
    "/cidades/{cidade_id}",
    summary="Remove uma cidade sem hoteis (admin)",
    **SEM_CONTEUDO,
)
def remover_cidade(
    cidade_id: uuid.UUID,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    CatalogoService(db).remover_cidade(cidade_id)


# --- quartos -------------------------------------------------------------


@router.patch(
    "/quartos/{quarto_id}",
    response_model=QuartoResponseSchema,
    summary="Edita um quarto (admin)",
)
def atualizar_quarto(
    quarto_id: uuid.UUID,
    payload: QuartoUpdateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return CatalogoService(db).atualizar_quarto(
        quarto_id, payload.model_dump(exclude_unset=True)
    )


@router.delete(
    "/quartos/{quarto_id}",
    summary="Remove um quarto que nunca foi reservado (admin)",
    **SEM_CONTEUDO,
)
def remover_quarto(
    quarto_id: uuid.UUID,
    db: Session = Depends(get_db),
    armazenamento=Depends(get_armazenamento_fotos),
    _admin=Depends(get_current_admin),
):
    fotos = FotoService(db, armazenamento)
    arquivos = fotos.arquivos_do_quarto(quarto_id)
    CatalogoService(db).remover_quarto(quarto_id)
    fotos.apagar_arquivos(arquivos)


# --- temporadas e servicos -------------------------------------------------


@router.patch(
    "/temporadas/{temporada_id}",
    response_model=TemporadaResponseSchema,
    summary="Edita uma temporada (admin)",
)
def atualizar_temporada(
    temporada_id: uuid.UUID,
    payload: TemporadaUpdateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return CatalogoService(db).atualizar_temporada(
        temporada_id, payload.model_dump(exclude_unset=True)
    )


@router.patch(
    "/servicos-adicionais/{servico_id}",
    response_model=ServicoAdicionalResponseSchema,
    summary="Edita ou reativa um servico adicional (admin)",
)
def atualizar_servico(
    servico_id: uuid.UUID,
    payload: ServicoAdicionalUpdateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return CatalogoService(db).atualizar_servico(
        servico_id, payload.model_dump(exclude_unset=True)
    )
