"""Despachante do outbox: publica no RabbitMQ as mensagens gravadas no banco.

Roda logo depois de cada requisicao (BackgroundTasks da API) e em laco no
worker de reservas, que reenvia o que ficou para tras quando o broker caiu.
"""

from __future__ import annotations

import logging
import uuid

from app.core import database, rabbitmq
from app.models.reserva import EventoAuditoria, StatusReserva
from app.repositories.outbox_repository import OutboxRepository
from app.repositories.reserva_repository import ReservaRepository
from app.services.transicoes import registrar_transicao

logger = logging.getLogger(__name__)


async def despachar_pendentes(sessao_factory=None, limite: int = 100) -> int:
    """Publica ate `limite` mensagens pendentes, em ordem; devolve quantas saiu."""
    fabrica = sessao_factory or database.SessionLocal
    with fabrica() as db:
        if not OutboxRepository(db).existe_pendente():
            return 0

    enviadas = 0
    atual = None
    try:
        async with rabbitmq.abrir_publicador() as publicar:
            while enviadas < limite:
                with fabrica() as db:
                    repositorio = OutboxRepository(db)
                    mensagem = repositorio.proxima_pendente()
                    if mensagem is None:
                        break
                    atual = mensagem.id
                    if mensagem.fila == rabbitmq.FILA_SOLICITACOES_RESERVA:
                        _registrar_entrada_na_fila(db, mensagem.payload)
                    repositorio.marcar_publicada(mensagem)
                    db.flush()
                    # Publica com a transacao aberta: se o broker falhar, o
                    # rollback desfaz o "publicada" e o "em_fila" juntos.
                    await publicar(
                        mensagem.fila, mensagem.payload, str(mensagem.mensagem_id)
                    )
                    db.commit()
                    enviadas += 1
                    atual = None
    except Exception as erro:
        logger.warning("Mensagens do outbox ficaram pendentes: %s", erro)
        _registrar_falha(fabrica, atual, erro)
    return enviadas


def _registrar_entrada_na_fila(db, payload: dict) -> None:
    reserva = ReservaRepository(db).get_para_atualizar(uuid.UUID(payload["reserva_id"]))
    if reserva is not None and reserva.status == StatusReserva.PENDENTE:
        registrar_transicao(
            db,
            reserva,
            StatusReserva.EM_FILA,
            evento=EventoAuditoria.RESERVA_EM_FILA,
            detalhe=f"Publicada na fila {rabbitmq.FILA_SOLICITACOES_RESERVA}.",
        )


def _registrar_falha(fabrica, mensagem_pk: int | None, erro: Exception) -> None:
    """Deixa a falha visivel na mensagem (tentativas e ultimo erro).

    Sem a mensagem da vez (a conexao caiu antes), anota na mais antiga. Usa
    SKIP LOCKED: na API este codigo roda no loop assincrono, e esperar a trava
    de outro despachante do mesmo loop travaria o processo inteiro.
    """
    try:
        with fabrica() as db:
            repositorio = OutboxRepository(db)
            alvo = repositorio.proxima_pendente(mensagem_pk)
            if alvo is not None:
                repositorio.registrar_falha(alvo, f"{type(erro).__name__}: {erro}")
                db.commit()
    except Exception:
        logger.exception("Nao foi possivel registrar a falha do outbox")
