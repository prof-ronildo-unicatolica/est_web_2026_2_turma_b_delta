"""Mudancas de estado da reserva: historico no PostgreSQL, auditoria e aviso
por e-mail no outbox.

Tudo entra na transacao de quem chama, entao estado, historico, evento de
auditoria e aviso sao gravados juntos ou nao sao gravados.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.rabbitmq import FILA_AUDITORIA_RESERVAS, FILA_QUARTO_LIBERADO
from app.models.reserva import (
    EventoAuditoria,
    HistoricoReserva,
    Reserva,
    StatusReserva,
    agora_utc,
)
from app.repositories.outbox_repository import OutboxRepository
from app.services import notificacoes


def registrar_criacao(db: Session, reserva: Reserva) -> None:
    _registrar(
        db,
        reserva,
        anterior=None,
        novo=reserva.status,
        evento=EventoAuditoria.RESERVA_SOLICITADA,
        detalhe="Solicitacao recebida; valor calculado pelo servidor.",
        dados=None,
    )


def registrar_transicao(
    db: Session,
    reserva: Reserva,
    novo_status: str,
    *,
    evento: str | None = None,
    detalhe: str | None = None,
    dados: dict | None = None,
) -> None:
    anterior = reserva.status
    reserva.status = novo_status
    _registrar(db, reserva, anterior, novo_status, evento, detalhe, dados)
    if (
        anterior in StatusReserva.OCUPAM_QUARTO
        and novo_status not in StatusReserva.OCUPAM_QUARTO
    ):
        OutboxRepository(db).adicionar(
            FILA_QUARTO_LIBERADO, {"reserva_id": str(reserva.id)}
        )
    # Confirmacao, recusa e cancelamento viram e-mail para o hospede.
    aviso = notificacoes.aviso_da_reserva(reserva)
    if aviso is not None:
        notificacoes.enfileirar(db, aviso)


def _registrar(db, reserva, anterior, novo, evento, detalhe, dados) -> None:
    detalhe = detalhe[:255] if detalhe else None
    db.add(
        HistoricoReserva(
            reserva_id=reserva.id,
            status_anterior=anterior,
            status_novo=novo,
            evento=evento,
            detalhe=detalhe,
        )
    )
    if evento is None:
        return

    evento_id = uuid.uuid4()
    OutboxRepository(db).adicionar(
        FILA_AUDITORIA_RESERVAS,
        {
            "evento_id": str(evento_id),
            "evento": evento,
            "reserva_id": str(reserva.id),
            "hospede_id": str(reserva.hospede_id),
            "quarto_id": str(reserva.quarto_id),
            "status_anterior": anterior,
            "status_novo": novo,
            "valor_total": str(reserva.valor_total),
            "detalhe": detalhe,
            "dados": dados or {},
            "ocorrido_em": agora_utc().isoformat(),
        },
        mensagem_id=evento_id,
    )
