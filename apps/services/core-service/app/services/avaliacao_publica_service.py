"""Avaliacoes que qualquer visitante ve na pagina do hotel."""

import uuid

from sqlalchemy.orm import Session

from app.repositories.hotel_repository import HotelRepository
from app.repositories.reserva_repository import AvaliacaoRepository
from app.services.reserva_service import RecursoNaoEncontradoError


def nome_publico(nome_completo: str) -> str:
    """'Maria da Silva' -> 'Maria S.': o comentario e publico, o nome inteiro nao."""
    partes = nome_completo.split()
    if not partes:
        return "Hospede"
    if len(partes) == 1:
        return partes[0]
    return f"{partes[0]} {partes[-1][0].upper()}."


class AvaliacaoPublicaService:
    def __init__(self, db: Session):
        self.hoteis = HotelRepository(db)
        self.avaliacoes = AvaliacaoRepository(db)

    def do_hotel(self, hotel_id: uuid.UUID, limite: int = 20) -> dict:
        if self.hoteis.get_by_id(hotel_id) is None:
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        media, total = self.avaliacoes.resumo_do_hotel(hotel_id)
        return {
            "hotel_id": hotel_id,
            "media": round(media, 1) if media is not None else None,
            "total": total,
            "avaliacoes": [
                {
                    "autor": nome_publico(nome),
                    "nota": avaliacao.nota,
                    "comentario": avaliacao.comentario,
                    "criada_em": avaliacao.criada_em,
                }
                for avaliacao, nome in self.avaliacoes.listar_do_hotel(hotel_id, limite)
            ],
        }
