import uuid

from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.favorito import Favorito
from app.models.hotel import Hotel


class FavoritoRepository:
    def __init__(self, db: Session):
        self.db = db

    def listar_hoteis(self, usuario_id: uuid.UUID) -> list[Hotel]:
        """Hoteis favoritos do usuario, do mais recente para o mais antigo."""
        return (
            self.db.query(Hotel)
            .join(Favorito, Favorito.hotel_id == Hotel.id)
            .options(joinedload(Hotel.cidade), selectinload(Hotel.comodidades))
            .filter(Favorito.usuario_id == usuario_id)
            .order_by(Favorito.criado_em.desc())
            .all()
        )

    def get(self, usuario_id: uuid.UUID, hotel_id: uuid.UUID) -> Favorito | None:
        return (
            self.db.query(Favorito)
            .filter(Favorito.usuario_id == usuario_id, Favorito.hotel_id == hotel_id)
            .first()
        )

    def adicionar(self, usuario_id: uuid.UUID, hotel_id: uuid.UUID) -> None:
        self.db.add(Favorito(usuario_id=usuario_id, hotel_id=hotel_id))
        self.db.commit()

    def remover(self, favorito: Favorito) -> None:
        self.db.delete(favorito)
        self.db.commit()
