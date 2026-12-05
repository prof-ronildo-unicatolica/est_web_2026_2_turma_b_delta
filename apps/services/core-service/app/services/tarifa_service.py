from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.reserva import CobrancaServico, ServicoAdicional, Temporada
from app.repositories.hotel_repository import HotelRepository
from app.repositories.tarifa_repository import (
    ServicoAdicionalRepository,
    TemporadaRepository,
)
from app.services.reserva_service import (
    ConflitoDeDadosError,
    DadosInvalidosError,
    PeriodoInvalidoError,
    RecursoNaoEncontradoError,
)


class TemporadaService:
    def __init__(self, db: Session):
        self.repository = TemporadaRepository(db)
        self.hoteis = HotelRepository(db)

    def criar(
        self,
        nome: str,
        data_inicio: date,
        data_fim: date,
        multiplicador: Decimal,
        hotel_id: uuid.UUID | None = None,
    ) -> Temporada:
        if data_fim < data_inicio:
            raise PeriodoInvalidoError(
                "A data final da temporada nao pode ser anterior a inicial."
            )
        if hotel_id is not None and not self.hoteis.get_by_id(hotel_id):
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        # Sem sobreposicao no mesmo escopo: cada noite tem um multiplicador so.
        if self.repository.existe_sobreposicao(hotel_id, data_inicio, data_fim):
            escopo = "esse hotel" if hotel_id else "a rede toda"
            raise ConflitoDeDadosError(
                f"Ja existe uma temporada para {escopo} nesse periodo."
            )
        return self.repository.create(
            nome=nome.strip(),
            data_inicio=data_inicio,
            data_fim=data_fim,
            multiplicador=multiplicador,
            hotel_id=hotel_id,
        )

    def listar(self, hotel_id: uuid.UUID | None = None) -> list[Temporada]:
        return self.repository.listar(hotel_id=hotel_id)

    def remover(self, temporada_id: uuid.UUID) -> None:
        temporada = self.repository.get_by_id(temporada_id)
        if temporada is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe temporada com id '{temporada_id}'."
            )
        self.repository.remover(temporada)


class ServicoAdicionalService:
    def __init__(self, db: Session):
        self.repository = ServicoAdicionalRepository(db)

    def criar(self, nome: str, preco: Decimal, cobranca: str) -> ServicoAdicional:
        nome = nome.strip()
        if cobranca not in CobrancaServico.TODOS:
            raise DadosInvalidosError(
                f"Cobranca invalida. Use uma destas: {', '.join(CobrancaServico.TODOS)}."
            )
        if self.repository.get_by_nome(nome):
            raise ConflitoDeDadosError(f"O servico '{nome}' ja esta cadastrado.")
        return self.repository.create(nome=nome, preco=preco, cobranca=cobranca)

    def listar(self, apenas_ativos: bool = True) -> list[ServicoAdicional]:
        return self.repository.listar(apenas_ativos=apenas_ativos)

    def desativar(self, servico_id: uuid.UUID) -> None:
        # Reservas antigas guardam o servico; por isso ele e desativado, nao apagado.
        servico = self.repository.get_by_id(servico_id)
        if servico is None or not servico.ativo:
            raise RecursoNaoEncontradoError(
                f"Nao existe servico adicional ativo com id '{servico_id}'."
            )
        self.repository.desativar(servico)
