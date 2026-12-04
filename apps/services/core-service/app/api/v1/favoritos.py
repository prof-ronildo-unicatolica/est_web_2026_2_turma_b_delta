import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.schemas.hotel import HotelResponseSchema
from app.services.favorito_service import FavoritoService

router = APIRouter(prefix="/favoritos", tags=["Favoritos"])

SEM_CONTEUDO = {"status_code": status.HTTP_204_NO_CONTENT, "response_class": Response}


@router.get(
    "",
    response_model=list[HotelResponseSchema],
    summary="Hoteis favoritos do usuario logado",
)
def listar_favoritos(
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    return FavoritoService(db).listar(usuario_atual.id)


@router.put("/{hotel_id}", summary="Marca o hotel como favorito", **SEM_CONTEUDO)
def adicionar_favorito(
    hotel_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    FavoritoService(db).adicionar(usuario_atual.id, hotel_id)


@router.delete("/{hotel_id}", summary="Tira o hotel dos favoritos", **SEM_CONTEUDO)
def remover_favorito(
    hotel_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    FavoritoService(db).remover(usuario_atual.id, hotel_id)
