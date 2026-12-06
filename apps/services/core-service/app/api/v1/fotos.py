"""Fotos dos hoteis e quartos: ver e publico; enviar, ordenar e apagar exige
administrador. Os arquivos ficam no MongoDB (GridFS)."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.armazenamento_fotos import TIPO_DAS_FOTOS, get_armazenamento_fotos
from app.core.database import get_db
from app.schemas.foto import FotoPosicaoSchema, FotoResponseSchema
from app.services.foto_service import LIMITE_DE_BYTES, FotoService

router = APIRouter(tags=["Fotos"])

SEM_CONTEUDO = {"status_code": status.HTTP_204_NO_CONTENT, "response_class": Response}
SOBRE_O_ARQUIVO = "Foto JPEG, PNG ou WebP de ate 5 MB"
# Foto nova sempre ganha id novo, entao o arquivo de um id nunca muda.
CACHE_DA_FOTO = "public, max-age=31536000, immutable"


def _ler(arquivo: UploadFile) -> bytes:
    # Um byte alem do limite basta para saber que passou.
    return arquivo.file.read(LIMITE_DE_BYTES + 1)


@router.get(
    "/hoteis/{hotel_id}/fotos",
    response_model=list[FotoResponseSchema],
    summary="Fotos do hotel, a capa primeiro",
)
def listar_fotos_do_hotel(hotel_id: uuid.UUID, db: Session = Depends(get_db)):
    return FotoService(db).listar_do_hotel(hotel_id)


@router.post(
    "/hoteis/{hotel_id}/fotos",
    response_model=FotoResponseSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Envia uma foto do hotel (admin)",
)
def enviar_foto_do_hotel(
    hotel_id: uuid.UUID,
    arquivo: UploadFile = File(description=SOBRE_O_ARQUIVO),
    db: Session = Depends(get_db),
    armazenamento=Depends(get_armazenamento_fotos),
    _admin=Depends(get_current_admin),
):
    return FotoService(db, armazenamento).adicionar_ao_hotel(hotel_id, _ler(arquivo))


@router.get(
    "/quartos/{quarto_id}/fotos",
    response_model=list[FotoResponseSchema],
    summary="Fotos do quarto, a capa primeiro",
)
def listar_fotos_do_quarto(quarto_id: uuid.UUID, db: Session = Depends(get_db)):
    return FotoService(db).listar_do_quarto(quarto_id)


@router.post(
    "/quartos/{quarto_id}/fotos",
    response_model=FotoResponseSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Envia uma foto do quarto (admin)",
)
def enviar_foto_do_quarto(
    quarto_id: uuid.UUID,
    arquivo: UploadFile = File(description=SOBRE_O_ARQUIVO),
    db: Session = Depends(get_db),
    armazenamento=Depends(get_armazenamento_fotos),
    _admin=Depends(get_current_admin),
):
    return FotoService(db, armazenamento).adicionar_ao_quarto(quarto_id, _ler(arquivo))


@router.get(
    "/fotos/{foto_id}",
    response_class=Response,
    summary="Arquivo da foto em WebP (grande ou miniatura)",
    responses={200: {"content": {TIPO_DAS_FOTOS: {}}}},
)
def baixar_foto(
    foto_id: uuid.UUID,
    tamanho: Literal["grande", "miniatura"] = "grande",
    db: Session = Depends(get_db),
    armazenamento=Depends(get_armazenamento_fotos),
):
    dados = FotoService(db, armazenamento).conteudo(
        foto_id, miniatura=tamanho == "miniatura"
    )
    return Response(
        content=dados,
        media_type=TIPO_DAS_FOTOS,
        headers={"Cache-Control": CACHE_DA_FOTO},
    )


@router.patch(
    "/fotos/{foto_id}",
    response_model=list[FotoResponseSchema],
    summary="Muda a posicao da foto no album; a posicao 0 e a capa (admin)",
)
def mover_foto(
    foto_id: uuid.UUID,
    payload: FotoPosicaoSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return FotoService(db).mover(foto_id, payload.posicao)


@router.delete("/fotos/{foto_id}", summary="Apaga a foto (admin)", **SEM_CONTEUDO)
def apagar_foto(
    foto_id: uuid.UUID,
    db: Session = Depends(get_db),
    armazenamento=Depends(get_armazenamento_fotos),
    _admin=Depends(get_current_admin),
):
    FotoService(db, armazenamento).apagar(foto_id)
