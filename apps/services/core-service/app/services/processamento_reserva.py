"""Processamento das solicitacoes de reserva consumidas da fila (lado do worker).

Cada passo grava o estado antes de seguir, entao uma mensagem reentregue
(worker caiu, conexao caiu) retoma de onde parou sem cobrar nem confirmar
duas vezes:

  pendente/em_fila -> processando (vaga segura) -> confirmada
                   -> recusada (sem vaga, pagamento recusado ou indisponivel)
"""

from __future__ import annotations

import json
import time
import uuid
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.reserva import EventoAuditoria, MotivoRecusa, Reserva, StatusReserva
from app.repositories.reserva_repository import QuartoRepository, ReservaRepository
from app.services.pagamento import PagamentoIndisponivelError, PagamentoRecusadoError
from app.services.transicoes import registrar_transicao

TENTATIVAS_PAGAMENTO = 3
ESPERA_INICIAL_PAGAMENTO = 0.5


class MensagemInvalidaError(Exception):
    """Mensagem que nunca vai poder ser processada: vai para a fila de descarte."""


class Resultado:
    CONFIRMADA = "confirmada"
    SEM_VAGA = MotivoRecusa.SEM_VAGA
    PAGAMENTO_RECUSADO = MotivoRecusa.PAGAMENTO_RECUSADO
    PAGAMENTO_INDISPONIVEL = MotivoRecusa.PAGAMENTO_INDISPONIVEL
    IGNORADA = "ignorada"


def ler_reserva_id(corpo: bytes) -> uuid.UUID:
    try:
        dados = json.loads(corpo)
        return uuid.UUID(str(dados["reserva_id"]))
    except (ValueError, KeyError, TypeError) as erro:
        raise MensagemInvalidaError(f"Mensagem sem reserva_id valido: {erro!r}") from erro


def processar_solicitacao(
    db: Session,
    reserva_id: uuid.UUID,
    gateway,
    *,
    tentativas_pagamento: int = TENTATIVAS_PAGAMENTO,
    esperar=time.sleep,
) -> str:
    reserva = db.get(Reserva, reserva_id)
    if reserva is None:
        raise MensagemInvalidaError(f"A reserva '{reserva_id}' nao existe.")

    if reserva.status in StatusReserva.AGUARDANDO:
        resultado = _segurar_vaga(db, reserva_id)
        if resultado is not None:
            return resultado
    elif reserva.status != StatusReserva.PROCESSANDO:
        # Ja confirmada, recusada ou cancelada: e uma reentrega, nada a fazer.
        return Resultado.IGNORADA

    # Aqui a reserva esta em processando: agora ou numa entrega anterior que caiu.
    return _cobrar(db, reserva_id, gateway, tentativas_pagamento, esperar)


def _segurar_vaga(db: Session, reserva_id: uuid.UUID) -> str | None:
    reservas = ReservaRepository(db)
    reserva = db.get(Reserva, reserva_id)
    # Trava o quarto primeiro: pedidos do mesmo quarto passam um de cada vez,
    # mesmo com varios workers. Pedidos de quartos diferentes nao se bloqueiam.
    QuartoRepository(db).bloquear(reserva.quarto_id)
    reserva = reservas.get_para_atualizar(reserva_id)
    if reserva.status not in StatusReserva.AGUARDANDO:
        db.rollback()
        return Resultado.IGNORADA

    if reservas.existe_conflito(
        reserva.quarto_id,
        reserva.check_in,
        reserva.check_out,
        ignorar_reserva_id=reserva.id,
    ):
        _marcar_recusada(db, reserva, MotivoRecusa.SEM_VAGA, "Quarto ja reservado.")
        db.commit()
        return Resultado.SEM_VAGA

    registrar_transicao(
        db,
        reserva,
        StatusReserva.PROCESSANDO,
        detalhe="Vaga reservada; pagamento em andamento.",
    )
    try:
        db.commit()
    except IntegrityError:
        # A restricao EXCLUDE do PostgreSQL barrou uma sobreposicao que escapou
        # da trava (por exemplo, outro processo sem a trava): e falta de vaga.
        db.rollback()
        reserva = reservas.get_para_atualizar(reserva_id)
        _marcar_recusada(db, reserva, MotivoRecusa.SEM_VAGA, "Quarto ja reservado.")
        db.commit()
        return Resultado.SEM_VAGA
    return None


def _cobrar(db, reserva_id, gateway, tentativas, esperar) -> str:
    reserva = db.get(Reserva, reserva_id)
    referencia, valor = str(reserva.id), Decimal(reserva.valor_total)
    # Nao segura transacao aberta enquanto espera o gateway.
    db.rollback()

    codigo = None
    for tentativa in range(1, tentativas + 1):
        try:
            codigo = gateway.cobrar(referencia=referencia, valor=valor)
            break
        except PagamentoRecusadoError as erro:
            return _finalizar_recusa(
                db, reserva_id, MotivoRecusa.PAGAMENTO_RECUSADO, str(erro)
            )
        except PagamentoIndisponivelError as erro:
            if tentativa == tentativas:
                return _finalizar_recusa(
                    db,
                    reserva_id,
                    MotivoRecusa.PAGAMENTO_INDISPONIVEL,
                    f"Gateway indisponivel apos {tentativas} tentativas: {erro}",
                )
            esperar(ESPERA_INICIAL_PAGAMENTO * 2 ** (tentativa - 1))

    reserva = ReservaRepository(db).get_para_atualizar(reserva_id)
    if reserva.status != StatusReserva.PROCESSANDO:
        db.rollback()
        return Resultado.IGNORADA
    reserva.pagamento_referencia = codigo
    registrar_transicao(
        db,
        reserva,
        StatusReserva.CONFIRMADA,
        evento=EventoAuditoria.PAGAMENTO_APROVADO,
        detalhe=f"Pagamento {codigo} aprovado.",
        dados={"pagamento_referencia": codigo},
    )
    db.commit()
    return Resultado.CONFIRMADA


def _finalizar_recusa(db, reserva_id, motivo: str, detalhe: str) -> str:
    reserva = ReservaRepository(db).get_para_atualizar(reserva_id)
    if reserva.status != StatusReserva.PROCESSANDO:
        db.rollback()
        return Resultado.IGNORADA
    _marcar_recusada(db, reserva, motivo, detalhe)
    db.commit()
    return motivo


def _marcar_recusada(db, reserva: Reserva, motivo: str, detalhe: str) -> None:
    # Recusada deixa de ocupar o quarto: a vaga volta a ficar livre.
    reserva.motivo_recusa = motivo
    registrar_transicao(db, reserva, StatusReserva.RECUSADA, detalhe=detalhe)


def marcar_erro_processamento(db: Session, reserva_id: uuid.UUID, erro: str) -> None:
    """Usado antes de mandar a mensagem para a fila de descarte: a reserva nao
    fica presa em processamento e o motivo aparece para o hospede."""
    reserva = ReservaRepository(db).get_para_atualizar(reserva_id)
    if reserva is None or reserva.status not in (
        StatusReserva.AGUARDANDO + (StatusReserva.PROCESSANDO,)
    ):
        db.rollback()
        return
    _marcar_recusada(db, reserva, MotivoRecusa.ERRO_PROCESSAMENTO, erro)
    db.commit()
