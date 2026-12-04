import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.hotel import Hotel
from app.repositories.favorito_repository import FavoritoRepository
from app.repositories.hotel_repository import HotelRepository
from app.services.reserva_service import RecursoNaoEncontradoError


class FavoritoService:
    """Adicionar e remover sao idempotentes: repetir o pedido nao muda nada."""

    def __init__(self, db: Session):
        self.db = db
        self.repository = FavoritoRepository(db)
        self.hoteis = HotelRepository(db)

    def listar(self, usuario_id: uuid.UUID) -> list[Hotel]:
        return self.repository.listar_hoteis(usuario_id)

    def adicionar(self, usuario_id: uuid.UUID, hotel_id: uuid.UUID) -> None:
        if self.hoteis.get_by_id(hotel_id) is None:
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        if self.repository.get(usuario_id, hotel_id) is not None:
            return
        try:
            self.repository.adicionar(usuario_id, hotel_id)
        except IntegrityError:
            # Dois cliques ao mesmo tempo: o outro pedido ja gravou o favorito.
            self.db.rollback()

    def remover(self, usuario_id: uuid.UUID, hotel_id: uuid.UUID) -> None:
        favorito = self.repository.get(usuario_id, hotel_id)
        if favorito is not None:
            self.repository.remover(favorito)
