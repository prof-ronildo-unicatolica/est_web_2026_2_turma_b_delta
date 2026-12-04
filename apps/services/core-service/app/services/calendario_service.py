"""Calendario de um quarto: que noites estao livres e quanto custa cada uma."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import relogio
from app.repositories.reserva_repository import QuartoRepository, ReservaRepository
from app.repositories.tarifa_repository import TemporadaRepository
from app.services.precificacao import arredondar, temporada_do_dia
from app.services.reserva_service import ANTECEDENCIA_MAXIMA, RecursoNaoEncontradoError

MAXIMO_DIAS = 62


class CalendarioService:
    def __init__(self, db: Session):
        self.quartos = QuartoRepository(db)
        self.reservas = ReservaRepository(db)
        self.temporadas = TemporadaRepository(db)

    def do_quarto(self, quarto_id: uuid.UUID, inicio: date, dias: int) -> dict:
        """Uma entrada por noite de [inicio, inicio + dias).

        A noite fica ocupada pelas mesmas reservas que bloqueiam o quarto na
        busca e no worker (processando ou confirmada). O preco e a diaria base
        (para os adultos inclusos) com a temporada do dia aplicada.
        """
        quarto = self.quartos.get_by_id(quarto_id)
        if quarto is None:
            raise RecursoNaoEncontradoError(f"Nao existe quarto com id '{quarto_id}'.")
        fim = inicio + timedelta(days=dias)

        ocupadas = set()
        for check_in, check_out in self.reservas.periodos_ocupados(quarto.id, inicio, fim):
            noite = max(check_in, inicio)
            while noite < min(check_out, fim):
                ocupadas.add(noite)
                noite += timedelta(days=1)

        temporadas = self.temporadas.listar_vigentes(
            quarto.hotel_id, inicio, fim - timedelta(days=1)
        )
        hoje = relogio.hoje()
        ultimo_check_in = hoje + ANTECEDENCIA_MAXIMA
        noites = []
        for deslocamento in range(dias):
            noite = inicio + timedelta(days=deslocamento)
            temporada = temporada_do_dia(noite, quarto.hotel_id, temporadas)
            if noite < hoje:
                motivo = "passado"
            elif noite > ultimo_check_in:
                motivo = "fora_do_periodo"
            elif noite in ocupadas:
                motivo = "ocupado"
            else:
                motivo = None
            multiplicador = Decimal(temporada.multiplicador) if temporada else Decimal("1")
            noites.append(
                {
                    "data": noite,
                    "disponivel": motivo is None,
                    "motivo": motivo,
                    "preco": (
                        None
                        if motivo in ("passado", "fora_do_periodo")
                        else arredondar(Decimal(quarto.preco_diaria) * multiplicador)
                    ),
                    "temporada": temporada.nome if temporada else None,
                }
            )
        return {
            "quarto_id": quarto.id,
            "adultos_inclusos": quarto.adultos_inclusos,
            "dias": noites,
        }
