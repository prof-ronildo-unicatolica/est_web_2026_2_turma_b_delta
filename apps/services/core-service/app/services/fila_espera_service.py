import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core import relogio
from app.models.fila_espera import InscricaoFilaEspera
from app.models.hotel import Hotel
from app.models.reserva import Quarto, Reserva, agora_utc
from app.models.usuario import Usuario
from app.repositories.reserva_repository import QuartoRepository, ReservaRepository
from app.services import notificacoes
from app.services.reserva_service import (
    ConflitoDeDadosError,
    RecursoNaoEncontradoError,
    validar_periodo,
)


class FilaEsperaService:
    def __init__(self, db: Session):
        self.db = db

    def inscrever(
        self,
        usuario_id: uuid.UUID,
        quarto_id: uuid.UUID,
        check_in: date,
        check_out: date,
    ):
        validar_periodo(check_in, check_out)
        quarto = QuartoRepository(self.db).bloquear(quarto_id)
        if quarto is None or not quarto.hotel.ativo:
            raise RecursoNaoEncontradoError("Quarto indisponível no catálogo.")

        if not ReservaRepository(self.db).existe_conflito(
            quarto_id, check_in, check_out
        ):
            raise ConflitoDeDadosError(
                "O quarto já está disponível. Consulte a disponibilidade novamente."
            )

        inscricao = self.db.scalar(
            select(InscricaoFilaEspera)
            .filter_by(
                usuario_id=usuario_id,
                quarto_id=quarto_id,
                check_in=check_in,
                check_out=check_out,
            )
            .with_for_update()
        )
        if inscricao is None:
            inscricao = InscricaoFilaEspera(
                usuario_id=usuario_id,
                quarto_id=quarto_id,
                check_in=check_in,
                check_out=check_out,
            )
            self.db.add(inscricao)
        inscricao.notificado_em = None
        self.db.commit()
        return inscricao

    def listar(self, usuario_id: uuid.UUID):
        return self.db.scalars(
            select(InscricaoFilaEspera)
            .options(
                joinedload(InscricaoFilaEspera.quarto)
                .joinedload(Quarto.hotel)
                .joinedload(Hotel.cidade)
            )
            .where(
                InscricaoFilaEspera.usuario_id == usuario_id,
                InscricaoFilaEspera.check_in >= relogio.hoje(),
            )
            .order_by(InscricaoFilaEspera.criado_em.desc())
        ).all()

    def remover(self, usuario_id: uuid.UUID, inscricao_id: uuid.UUID):
        inscricao = self.db.scalar(
            select(InscricaoFilaEspera)
            .filter_by(
                id=inscricao_id,
                usuario_id=usuario_id,
            )
            .with_for_update()
        )
        if inscricao is None:
            raise RecursoNaoEncontradoError("Inscrição não encontrada.")
        self.db.delete(inscricao)
        self.db.commit()

    def notificar_liberacao(self, reserva_id: uuid.UUID):
        reserva = self.db.get(Reserva, reserva_id)
        if reserva is None:
            return
        quarto = QuartoRepository(self.db).bloquear(reserva.quarto_id)
        if quarto is None or not quarto.hotel.ativo:
            return
        candidatas = self.db.scalars(
            select(InscricaoFilaEspera)
            .where(
                InscricaoFilaEspera.quarto_id == reserva.quarto_id,
                InscricaoFilaEspera.notificado_em.is_(None),
                InscricaoFilaEspera.check_in >= relogio.hoje(),
                InscricaoFilaEspera.check_in < reserva.check_out,
                InscricaoFilaEspera.check_out > reserva.check_in,
            )
            .with_for_update()
        ).all()
        reservas = ReservaRepository(self.db)
        for inscricao in candidatas:
            if not reservas.existe_conflito(
                quarto.id, inscricao.check_in, inscricao.check_out
            ):
                inscricao.notificado_em = agora_utc()
                # O aviso por e-mail sai na mesma transacao da marcacao.
                usuario = self.db.get(Usuario, inscricao.usuario_id)
                if usuario is not None:
                    notificacoes.enfileirar(
                        self.db, notificacoes.aviso_de_vaga(inscricao, usuario, quarto)
                    )
        self.db.commit()
