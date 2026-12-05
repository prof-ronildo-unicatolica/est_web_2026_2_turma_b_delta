from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.reserva import ServicoAdicional, Temporada


class TemporadaRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        nome: str,
        data_inicio: date,
        data_fim: date,
        multiplicador: Decimal,
        hotel_id: uuid.UUID | None,
    ) -> Temporada:
        temporada = Temporada(
            nome=nome,
            data_inicio=data_inicio,
            data_fim=data_fim,
            multiplicador=multiplicador,
            hotel_id=hotel_id,
        )
        self.db.add(temporada)
        self.db.commit()
        self.db.refresh(temporada)
        return temporada

    def get_by_id(self, temporada_id: uuid.UUID) -> Temporada | None:
        return self.db.get(Temporada, temporada_id)

    def listar(self, hotel_id: uuid.UUID | None = None) -> list[Temporada]:
        consulta = self.db.query(Temporada)
        if hotel_id is not None:
            consulta = consulta.filter(
                or_(Temporada.hotel_id == hotel_id, Temporada.hotel_id.is_(None))
            )
        return consulta.order_by(Temporada.data_inicio).all()

    def listar_vigentes(
        self, hotel_id: uuid.UUID, inicio: date, fim: date
    ) -> list[Temporada]:
        """Temporadas do hotel ou da rede que tocam o intervalo [inicio, fim]."""
        return (
            self.db.query(Temporada)
            .filter(
                or_(Temporada.hotel_id == hotel_id, Temporada.hotel_id.is_(None)),
                Temporada.data_inicio <= fim,
                Temporada.data_fim >= inicio,
            )
            .all()
        )

    def existe_sobreposicao(
        self, hotel_id: uuid.UUID | None, inicio: date, fim: date
    ) -> bool:
        consulta = self.db.query(Temporada).filter(
            Temporada.data_inicio <= fim, Temporada.data_fim >= inicio
        )
        if hotel_id is None:
            consulta = consulta.filter(Temporada.hotel_id.is_(None))
        else:
            consulta = consulta.filter(Temporada.hotel_id == hotel_id)
        return self.db.query(consulta.exists()).scalar()

    def remover(self, temporada: Temporada) -> None:
        self.db.delete(temporada)
        self.db.commit()


class ServicoAdicionalRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, nome: str, preco: Decimal, cobranca: str) -> ServicoAdicional:
        servico = ServicoAdicional(nome=nome, preco=preco, cobranca=cobranca)
        self.db.add(servico)
        self.db.commit()
        self.db.refresh(servico)
        return servico

    def get_by_id(self, servico_id: uuid.UUID) -> ServicoAdicional | None:
        return self.db.get(ServicoAdicional, servico_id)

    def get_by_nome(self, nome: str) -> ServicoAdicional | None:
        return (
            self.db.query(ServicoAdicional)
            .filter(ServicoAdicional.nome == nome)
            .first()
        )

    def get_by_ids(self, ids: list[uuid.UUID]) -> list[ServicoAdicional]:
        if not ids:
            return []
        return (
            self.db.query(ServicoAdicional).filter(ServicoAdicional.id.in_(ids)).all()
        )

    def listar(self, apenas_ativos: bool = True) -> list[ServicoAdicional]:
        consulta = self.db.query(ServicoAdicional)
        if apenas_ativos:
            consulta = consulta.filter(ServicoAdicional.ativo.is_(True))
        return consulta.order_by(ServicoAdicional.nome).all()

    def desativar(self, servico: ServicoAdicional) -> None:
        servico.ativo = False
        self.db.commit()
