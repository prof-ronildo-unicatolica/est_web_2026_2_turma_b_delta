from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.reserva import Avaliacao, Hospede, Quarto, Reserva, StatusReserva


class HospedeRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        nome: str,
        cpf: str,
        email: str,
        telefone: str | None,
        usuario_id: uuid.UUID,
    ) -> Hospede:
        hospede = Hospede(
            nome=nome,
            cpf=cpf,
            email=email,
            telefone=telefone,
            usuario_id=usuario_id,
        )
        self.db.add(hospede)
        self.db.commit()
        self.db.refresh(hospede)
        return hospede

    def get_by_usuario_id(self, usuario_id: uuid.UUID) -> Hospede | None:
        return (
            self.db.query(Hospede)
            .filter(Hospede.usuario_id == usuario_id)
            .first()
        )

    def listar(self) -> list[Hospede]:
        return self.db.query(Hospede).order_by(Hospede.nome).all()

    def get_by_id(self, hospede_id: uuid.UUID) -> Hospede | None:
        return self.db.query(Hospede).filter(Hospede.id == hospede_id).first()

    def get_by_cpf(self, cpf: str) -> Hospede | None:
        return self.db.query(Hospede).filter(Hospede.cpf == cpf).first()

    def get_by_email(self, email: str) -> Hospede | None:
        return self.db.query(Hospede).filter(Hospede.email == email).first()


class QuartoRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        hotel_id: uuid.UUID,
        numero: str,
        tipo: str,
        capacidade: int,
        preco_diaria,
        adultos_inclusos: int,
        valor_adulto_extra: Decimal,
        max_adultos: int | None = None,
        max_criancas: int | None = None,
    ) -> Quarto:
        quarto = Quarto(
            hotel_id=hotel_id,
            numero=numero,
            tipo=tipo,
            capacidade=capacidade,
            max_adultos=max_adultos,
            max_criancas=max_criancas,
            preco_diaria=preco_diaria,
            adultos_inclusos=adultos_inclusos,
            valor_adulto_extra=valor_adulto_extra,
        )
        self.db.add(quarto)
        self.db.flush()
        self.db.refresh(quarto)
        return quarto

    def _base_query(self):
        return self.db.query(Quarto).options(joinedload(Quarto.hotel))

    def listar(self, hotel_id: uuid.UUID | None = None) -> list[Quarto]:
        consulta = self._base_query()
        if hotel_id is not None:
            consulta = consulta.filter(Quarto.hotel_id == hotel_id)
        return consulta.order_by(Quarto.numero).all()

    def get_by_id(self, quarto_id: uuid.UUID) -> Quarto | None:
        return self._base_query().filter(Quarto.id == quarto_id).first()

    def get_by_hotel_e_numero(self, hotel_id: uuid.UUID, numero: str) -> Quarto | None:
        return (
            self.db.query(Quarto)
            .filter(Quarto.hotel_id == hotel_id, Quarto.numero == numero)
            .first()
        )

    def bloquear(self, quarto_id: uuid.UUID) -> Quarto | None:
        """SELECT ... FOR UPDATE: quem processa o mesmo quarto espera aqui ate o commit."""
        return self.db.execute(
            select(Quarto).where(Quarto.id == quarto_id).with_for_update()
        ).scalar_one_or_none()

    def listar_disponiveis(
        self, hotel_id: uuid.UUID, check_in: date, check_out: date
    ) -> list[Quarto]:
        ocupados = select(Reserva.quarto_id).where(
            Reserva.status.in_(StatusReserva.OCUPAM_QUARTO),
            Reserva.check_in < check_out,
            Reserva.check_out > check_in,
        )
        return (
            self._base_query()
            .filter(Quarto.hotel_id == hotel_id, ~Quarto.id.in_(ocupados))
            .order_by(Quarto.numero)
            .all()
        )

    def listar_disponiveis_por_hoteis(
        self,
        hotel_ids: list[uuid.UUID],
        check_in: date,
        check_out: date,
        capacidade_minima: int,
        adultos: int = 0,
        criancas: int = 0,
    ) -> list[Quarto]:
        consulta, disponivel = self._consulta_busca(
            hotel_ids, check_in, check_out, capacidade_minima, adultos, criancas
        )
        return consulta.filter(disponivel).all()

    def listar_com_disponibilidade_por_hoteis(
        self, hotel_ids, check_in, check_out, capacidade_minima, adultos, criancas
    ):
        consulta, disponivel = self._consulta_busca(
            hotel_ids, check_in, check_out, capacidade_minima, adultos, criancas
        )
        return consulta.add_columns(disponivel.label("disponivel")).all()

    def _consulta_busca(self, hotel_ids, check_in, check_out, capacidade_minima, adultos, criancas):
        ocupados = select(Reserva.quarto_id).where(
            Reserva.status.in_(StatusReserva.OCUPAM_QUARTO),
            Reserva.check_in < check_out,
            Reserva.check_out > check_in,
        )

        consulta = (
            self._base_query()
            .filter(
                Quarto.hotel_id.in_(hotel_ids),
                Quarto.capacidade >= capacidade_minima,
                func.coalesce(Quarto.max_adultos, Quarto.capacidade) >= adultos,
                func.coalesce(Quarto.max_criancas, Quarto.capacidade) >= criancas,
            )
            .order_by(Quarto.hotel_id, Quarto.numero)
        )
        return consulta, ~Quarto.id.in_(ocupados)


class ReservaRepository:
    def __init__(self, db: Session):
        self.db = db

    def _base_query(self):
        return self.db.query(Reserva).options(
            joinedload(Reserva.hospede),
            joinedload(Reserva.quarto).joinedload(Quarto.hotel),
        )

    def adicionar(self, reserva: Reserva) -> Reserva:
        """Inclui a reserva na transacao atual; quem chama decide o commit."""
        self.db.add(reserva)
        self.db.flush()
        return reserva

    def listar(
        self,
        hospede_id: uuid.UUID | None = None,
        quarto_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> list[Reserva]:
        consulta = self._base_query()
        if hospede_id is not None:
            consulta = consulta.filter(Reserva.hospede_id == hospede_id)
        if quarto_id is not None:
            consulta = consulta.filter(Reserva.quarto_id == quarto_id)
        if status is not None:
            consulta = consulta.filter(Reserva.status == status)
        return consulta.order_by(Reserva.check_in).all()

    def get_by_id(self, reserva_id: uuid.UUID) -> Reserva | None:
        return self._base_query().filter(Reserva.id == reserva_id).first()

    def get_para_atualizar(self, reserva_id: uuid.UUID) -> Reserva | None:
        """Le a reserva ja travada (SELECT ... FOR UPDATE) e com dados atualizados."""
        return self.db.get(
            Reserva, reserva_id, with_for_update=True, populate_existing=True
        )

    def get_by_chave_idempotencia(
        self, hospede_id: uuid.UUID, chave: str
    ) -> Reserva | None:
        return (
            self._base_query()
            .filter(
                Reserva.hospede_id == hospede_id, Reserva.chave_idempotencia == chave
            )
            .first()
        )

    def existe_conflito(
        self,
        quarto_id: uuid.UUID,
        check_in: date,
        check_out: date,
        ignorar_reserva_id: uuid.UUID | None = None,
    ) -> bool:
        consulta = self.db.query(Reserva).filter(
            Reserva.quarto_id == quarto_id,
            Reserva.status.in_(StatusReserva.OCUPAM_QUARTO),
            Reserva.check_in < check_out,
            Reserva.check_out > check_in,
        )
        if ignorar_reserva_id is not None:
            consulta = consulta.filter(Reserva.id != ignorar_reserva_id)
        return self.db.query(consulta.exists()).scalar()

    def periodos_ocupados(
        self, quarto_id: uuid.UUID, inicio: date, fim: date
    ) -> list[tuple[date, date]]:
        """(check_in, check_out) das estadias que seguram o quarto em [inicio, fim)."""
        consulta = self.db.query(Reserva.check_in, Reserva.check_out).filter(
            Reserva.quarto_id == quarto_id,
            Reserva.status.in_(StatusReserva.OCUPAM_QUARTO),
            Reserva.check_in < fim,
            Reserva.check_out > inicio,
        )
        return [(check_in, check_out) for check_in, check_out in consulta]

    def existe_solicitacao_ativa(
        self,
        hospede_id: uuid.UUID,
        quarto_id: uuid.UUID,
        check_in: date,
        check_out: date,
    ) -> bool:
        consulta = self.db.query(Reserva).filter(
            Reserva.hospede_id == hospede_id,
            Reserva.quarto_id == quarto_id,
            Reserva.status.in_(StatusReserva.ATIVAS),
            Reserva.check_in < check_out,
            Reserva.check_out > check_in,
        )
        return self.db.query(consulta.exists()).scalar()


class AvaliacaoRepository:
    def __init__(self, db: Session):
        self.db = db

    def medias_por_hotel(self, hotel_ids: list[uuid.UUID]) -> dict[str, float]:
        consulta = (
            select(Quarto.hotel_id, func.avg(Avaliacao.nota))
            .select_from(Avaliacao)
            .join(Reserva, Reserva.id == Avaliacao.reserva_id)
            .join(Quarto, Quarto.id == Reserva.quarto_id)
            .where(Quarto.hotel_id.in_(hotel_ids))
            .group_by(Quarto.hotel_id)
        )
        return {str(hotel_id): float(media) for hotel_id, media in self.db.execute(consulta)}

    def resumo_do_hotel(self, hotel_id: uuid.UUID) -> tuple[float | None, int]:
        media, total = self.db.execute(
            select(func.avg(Avaliacao.nota), func.count(Avaliacao.id))
            .select_from(Avaliacao)
            .join(Reserva, Reserva.id == Avaliacao.reserva_id)
            .join(Quarto, Quarto.id == Reserva.quarto_id)
            .where(Quarto.hotel_id == hotel_id)
        ).one()
        return (float(media) if media is not None else None), total

    def listar_do_hotel(
        self, hotel_id: uuid.UUID, limite: int
    ) -> list[tuple[Avaliacao, str]]:
        """Avaliacoes mais recentes do hotel, com o nome de quem avaliou."""
        consulta = (
            select(Avaliacao, Hospede.nome)
            .join(Reserva, Reserva.id == Avaliacao.reserva_id)
            .join(Quarto, Quarto.id == Reserva.quarto_id)
            .join(Hospede, Hospede.id == Avaliacao.hospede_id)
            .where(Quarto.hotel_id == hotel_id)
            .order_by(Avaliacao.criada_em.desc())
            .limit(limite)
        )
        return [(avaliacao, nome) for avaliacao, nome in self.db.execute(consulta)]

    def get_by_reserva(self, reserva_id: uuid.UUID) -> Avaliacao | None:
        return (
            self.db.query(Avaliacao).filter(Avaliacao.reserva_id == reserva_id).first()
        )

    def create(
        self,
        reserva_id: uuid.UUID,
        hospede_id: uuid.UUID,
        nota: int,
        comentario: str | None,
    ) -> Avaliacao:
        avaliacao = Avaliacao(
            reserva_id=reserva_id,
            hospede_id=hospede_id,
            nota=nota,
            comentario=comentario,
        )
        self.db.add(avaliacao)
        self.db.commit()
        self.db.refresh(avaliacao)
        return avaliacao
