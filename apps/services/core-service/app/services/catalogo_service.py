"""Regras da administracao do catalogo (Frente 2).

Os erros reaproveitam as excecoes de reserva_service, que o main.py ja
converte em 404 (nao encontrado) e 409 (conflito).
"""

from __future__ import annotations

import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.hotel import Cidade, Comodidade, Hotel
from app.models.reserva import Quarto, Reserva, StatusReserva
from app.services.reserva_service import (
    ConflitoDeDadosError,
    RecursoNaoEncontradoError,
)


class CatalogoService:
    def __init__(self, db: Session):
        self.db = db

    # --- auxiliares -----------------------------------------------------

    def _salvar(self, objeto):
        self.db.add(objeto)
        self.db.commit()
        self.db.refresh(objeto)
        return objeto

    def _remover(self, objeto) -> None:
        self.db.delete(objeto)
        self.db.commit()

    def buscar_hotel(self, hotel_id: uuid.UUID) -> Hotel:
        hotel = (
            self.db.query(Hotel)
            .options(joinedload(Hotel.cidade), joinedload(Hotel.comodidades))
            .filter(Hotel.id == hotel_id)
            .first()
        )
        if hotel is None:
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        return hotel

    # --- comodidades ----------------------------------------------------

    def criar_comodidade(self, nome: str) -> Comodidade:
        existente = (
            self.db.query(Comodidade)
            .filter(func.lower(Comodidade.nome) == nome.lower())
            .first()
        )
        if existente:
            raise ConflitoDeDadosError(f"A comodidade '{nome}' ja existe.")
        return self._salvar(Comodidade(nome=nome))

    def listar_comodidades(self) -> list[Comodidade]:
        return self.db.query(Comodidade).order_by(Comodidade.nome).all()

    def remover_comodidade(self, comodidade_id: uuid.UUID) -> None:
        comodidade = self.db.get(Comodidade, comodidade_id)
        if comodidade is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe comodidade com id '{comodidade_id}'."
            )
        self._remover(comodidade)

    def definir_comodidades_do_hotel(
        self, hotel_id: uuid.UUID, comodidade_ids: list[uuid.UUID]
    ) -> Hotel:
        hotel = self.buscar_hotel(hotel_id)
        ids = set(comodidade_ids)
        comodidades = (
            self.db.query(Comodidade).filter(Comodidade.id.in_(ids)).all()
            if ids
            else []
        )
        faltando = ids - {c.id for c in comodidades}
        if faltando:
            raise RecursoNaoEncontradoError(
                f"Comodidades inexistentes: {', '.join(map(str, faltando))}."
            )
        hotel.comodidades = comodidades
        return self._salvar(hotel)

    # --- hotel ----------------------------------------------------------

    def atualizar_hotel(self, hotel_id: uuid.UUID, dados: dict) -> Hotel:
        hotel = self.buscar_hotel(hotel_id)
        cidade_id = dados.get("cidade_id")
        if cidade_id is not None and self.db.get(Cidade, cidade_id) is None:
            raise RecursoNaoEncontradoError(f"Nao existe cidade com id '{cidade_id}'.")
        for campo, valor in dados.items():
            setattr(hotel, campo, valor)
        return self._salvar(hotel)

    def remover_hotel(self, hotel_id: uuid.UUID) -> None:
        hotel = self.buscar_hotel(hotel_id)
        # Nao apagar hotel que ainda tem hospede com reserva em aberto.
        reserva_ativa = (
            self.db.query(Reserva.id)
            .join(Quarto, Reserva.quarto_id == Quarto.id)
            .filter(
                Quarto.hotel_id == hotel_id,
                Reserva.status.in_(StatusReserva.ATIVAS),
            )
            .first()
        )
        if reserva_ativa:
            raise ConflitoDeDadosError(
                "O hotel tem reservas em andamento e nao pode ser removido."
            )
        self._remover(hotel)
