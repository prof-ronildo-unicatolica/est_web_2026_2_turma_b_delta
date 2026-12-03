from sqlalchemy.orm import Session

from app.models.hotel import Cidade, Hotel
from app.models.outbox import OutboxEvento
from app.repositories.hotel_repository import CidadeRepository, HotelRepository


class RegraDeNegocioError(Exception):
    pass


class CidadeJaExisteError(RegraDeNegocioError):
    pass


class CidadeNaoEncontradaError(RegraDeNegocioError):
    pass


class CidadeService:
    def __init__(self, db: Session):
        self.repository = CidadeRepository(db)

    def criar(self, nome: str, **dados) -> Cidade:
        nome = nome.strip()
        if self.repository.get_by_nome(nome):
            raise CidadeJaExisteError(f"Ja existe uma cidade chamada '{nome}'.")
        return self.repository.create(nome=nome, **dados)

    def listar(self) -> list[Cidade]:
        return self.repository.list()


class HotelService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = HotelRepository(db)
        self.cidades = CidadeRepository(db)

    def criar(self, nome: str, cidade_id, **dados) -> Hotel:
        nome = nome.strip()

        if not self.cidades.get_by_id(cidade_id):
            raise CidadeNaoEncontradaError(
                f"Nao existe cidade com id '{cidade_id}'."
            )

        try:
            hotel = self.repository.create(
                nome=nome,
                cidade_id=cidade_id,
                **dados,
            )

            evento = OutboxEvento(
                tipo_evento="catalogo.hotel.atualizar",
                agregado_id=hotel.id,
                dados={"hotel_id": str(hotel.id)},
            )

            self.db.add(evento)
            self.db.commit()
            self.db.refresh(hotel)

            return hotel

        except Exception:
            self.db.rollback()
            raise

    def listar(self, cidade_id=None) -> list[Hotel]:
        if cidade_id is None:
            return self.repository.list()

        if not self.cidades.get_by_id(cidade_id):
            raise CidadeNaoEncontradaError(
                f"Nao existe cidade com id '{cidade_id}'."
            )

        return self.repository.list_by_cidade(cidade_id)
