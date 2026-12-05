"""Avisos por e-mail ao hospede.

Quem muda o estado (transicoes.py e a fila de espera) grava o aviso no outbox
na mesma transacao, ja com os dados que o e-mail precisa. O notificacao-worker
le a fila notificacoes-email, monta o texto e envia. Assim o e-mail mostra os
dados do momento do evento, e nenhum aviso se perde se o RabbitMQ cair.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import correio
from app.core.config import settings
from app.core.rabbitmq import FILA_NOTIFICACOES_EMAIL
from app.core.relogio import FUSO_HOTEL
from app.models.notificacao import NotificacaoEnviada
from app.models.reserva import MotivoRecusa, Reserva, StatusReserva, TipoTarifa
from app.repositories.outbox_repository import OutboxRepository
from app.services.precificacao import (
    HORA_CHECKIN,
    HORA_CHECKOUT,
    prazo_cancelamento_gratuito,
)

RESERVA_CONFIRMADA = "RESERVA_CONFIRMADA"
RESERVA_RECUSADA = "RESERVA_RECUSADA"
RESERVA_CANCELADA = "RESERVA_CANCELADA"
VAGA_LIBERADA = "VAGA_LIBERADA"

TIPO_POR_STATUS = {
    StatusReserva.CONFIRMADA: RESERVA_CONFIRMADA,
    StatusReserva.RECUSADA: RESERVA_RECUSADA,
    StatusReserva.CANCELADA: RESERVA_CANCELADA,
}

MOTIVOS_DE_RECUSA = {
    MotivoRecusa.SEM_VAGA: "o quarto já foi reservado por outra pessoa para essas datas",
    MotivoRecusa.PAGAMENTO_RECUSADO: "o pagamento não foi aprovado",
    MotivoRecusa.PAGAMENTO_INDISPONIVEL: "o serviço de pagamento estava indisponível",
    MotivoRecusa.ERRO_PROCESSAMENTO: "houve um erro ao processar o pedido",
}
# Recusas que acontecem antes de qualquer cobranca. O erro de processamento
# pode vir depois do pagamento aprovado, entao o e-mail nao promete nada.
RECUSAS_SEM_COBRANCA = {
    MotivoRecusa.SEM_VAGA,
    MotivoRecusa.PAGAMENTO_RECUSADO,
    MotivoRecusa.PAGAMENTO_INDISPONIVEL,
}

ASSINATURA = "\n\nAtenciosamente,\nRede Hoteleira"


class AvisoInvalidoError(Exception):
    """Mensagem que nunca vai virar e-mail: vai para a fila de descarte."""


class FalhaNoEnvioError(Exception):
    """O servidor de e-mail nao aceitou a mensagem; vale tentar de novo."""


@dataclass(frozen=True)
class Email:
    destinatario: str
    assunto: str
    texto: str


# --- o que vai para a fila -------------------------------------------------


def aviso_da_reserva(reserva: Reserva) -> dict | None:
    """Aviso do status atual da reserva, ou None se esse status nao avisa."""
    tipo = TIPO_POR_STATUS.get(reserva.status)
    if tipo is None:
        return None
    prazo = None
    if tipo == RESERVA_CONFIRMADA and reserva.tipo_tarifa == TipoTarifa.REEMBOLSAVEL:
        prazo = prazo_cancelamento_gratuito(reserva.check_in).isoformat()
    return {
        "tipo": tipo,
        "evento_id": str(uuid.uuid4()),
        "para": reserva.hospede.email,
        "nome": reserva.hospede.nome,
        "reserva_id": str(reserva.id),
        "hotel": reserva.quarto.hotel.nome,
        "quarto": reserva.quarto.numero,
        "check_in": reserva.check_in.isoformat(),
        "check_out": reserva.check_out.isoformat(),
        "valor_total": str(reserva.valor_total),
        "cancelamento_gratuito_ate": prazo,
        "motivo_recusa": reserva.motivo_recusa,
        "valor_multa": _texto(reserva.valor_multa),
        "valor_reembolso": _texto(reserva.valor_reembolso),
    }


def aviso_de_vaga(inscricao, usuario, quarto) -> dict:
    """Aviso para quem esta na fila de espera de um quarto que ficou livre."""
    return {
        "tipo": VAGA_LIBERADA,
        "evento_id": str(uuid.uuid4()),
        "para": usuario.email,
        "nome": usuario.nome,
        "hotel": quarto.hotel.nome,
        "quarto": quarto.numero,
        "check_in": inscricao.check_in.isoformat(),
        "check_out": inscricao.check_out.isoformat(),
    }


def enfileirar(db: Session, aviso: dict) -> None:
    """Grava o aviso no outbox, na transacao de quem chamou."""
    OutboxRepository(db).adicionar(
        FILA_NOTIFICACOES_EMAIL, aviso, mensagem_id=uuid.UUID(aviso["evento_id"])
    )


# --- como o aviso vira e-mail ----------------------------------------------


def _texto(valor) -> str | None:
    return None if valor is None else str(valor)


def _data(texto_iso: str) -> str:
    return date.fromisoformat(texto_iso).strftime("%d/%m/%Y")


def _momento(texto_iso: str) -> str:
    momento = datetime.fromisoformat(texto_iso).astimezone(FUSO_HOTEL)
    return momento.strftime("%d/%m/%Y às %H:%M")


def _reais(texto: str) -> str:
    inteiro, centavos = f"{Decimal(texto):,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def _estadia(aviso: dict) -> str:
    return (
        f"Hotel: {aviso['hotel']}\n"
        f"Quarto: {aviso['quarto']}\n"
        f"Entrada: {_data(aviso['check_in'])} (a partir das {HORA_CHECKIN:%H}h)\n"
        f"Saída: {_data(aviso['check_out'])} (até as {HORA_CHECKOUT:%H}h)"
    )


def _confirmada(aviso: dict) -> tuple[str, str]:
    if aviso.get("cancelamento_gratuito_ate"):
        politica = (
            "Cancelamento gratuito até "
            f"{_momento(aviso['cancelamento_gratuito_ate'])} (horário do hotel)."
        )
    else:
        politica = "Tarifa não reembolsável: o cancelamento não devolve o valor pago."
    return (
        f"Reserva confirmada - {aviso['hotel']}",
        f"Olá, {aviso['nome']}!\n\n"
        "Sua reserva foi confirmada.\n\n"
        f"{_estadia(aviso)}\n"
        f"Valor total: {_reais(aviso['valor_total'])}\n"
        f"Código da reserva: {aviso['reserva_id']}\n\n"
        f"{politica}" + ASSINATURA,
    )


def _recusada(aviso: dict) -> tuple[str, str]:
    motivo = MOTIVOS_DE_RECUSA.get(
        aviso.get("motivo_recusa"), "não foi possível concluir o pedido"
    )
    cobranca = (
        " Nenhum valor foi cobrado."
        if aviso.get("motivo_recusa") in RECUSAS_SEM_COBRANCA
        else ""
    )
    return (
        f"Não foi possível confirmar sua reserva - {aviso['hotel']}",
        f"Olá, {aviso['nome']}.\n\n"
        f"Não conseguimos confirmar sua reserva porque {motivo}.{cobranca}\n\n"
        f"{_estadia(aviso)}\n\n"
        "Você pode buscar outro quarto ou entrar na fila de espera deste." + ASSINATURA,
    )


def _cancelada(aviso: dict) -> tuple[str, str]:
    return (
        f"Reserva cancelada - {aviso['hotel']}",
        f"Olá, {aviso['nome']}.\n\n"
        "Sua reserva foi cancelada.\n\n"
        f"{_estadia(aviso)}\n"
        f"Código da reserva: {aviso['reserva_id']}\n\n"
        f"Multa: {_reais(aviso.get('valor_multa') or '0')}\n"
        f"Reembolso: {_reais(aviso.get('valor_reembolso') or '0')}" + ASSINATURA,
    )


def _vaga(aviso: dict) -> tuple[str, str]:
    return (
        f"Vaga liberada - {aviso['hotel']}",
        f"Olá, {aviso['nome']}!\n\n"
        "O quarto da sua fila de espera ficou livre nas datas que você pediu.\n\n"
        f"{_estadia(aviso)}\n\n"
        "A vaga não fica guardada: garante quem reservar primeiro.\n"
        f"Reserve em: {settings.FRONTEND_URL.rstrip('/')}/#busca-hoteis" + ASSINATURA,
    )


MODELOS = {
    RESERVA_CONFIRMADA: _confirmada,
    RESERVA_RECUSADA: _recusada,
    RESERVA_CANCELADA: _cancelada,
    VAGA_LIBERADA: _vaga,
}


def montar_email(aviso: dict) -> Email:
    try:
        assunto, texto = MODELOS[aviso["tipo"]](aviso)
        return Email(destinatario=aviso["para"], assunto=assunto, texto=texto)
    except (KeyError, TypeError, ValueError, ArithmeticError) as erro:
        raise AvisoInvalidoError(
            f"Aviso incompleto ou desconhecido: {erro!r}"
        ) from erro


class NotificacaoService:
    def __init__(self, db: Session, enviar_email=None):
        self.db = db
        self.enviar_email = enviar_email or correio.enviar_email

    def enviar(self, aviso: dict) -> str:
        """Envia o aviso e devolve 'enviado', ou 'repetido' se ja tinha ido."""
        try:
            evento_id = uuid.UUID(str(aviso["evento_id"]))
        except (KeyError, ValueError) as erro:
            raise AvisoInvalidoError("Aviso sem evento_id valido.") from erro
        if self._ja_enviado(evento_id):
            return "repetido"

        email = montar_email(aviso)
        if not self.enviar_email(email.destinatario, email.assunto, email.texto):
            raise FalhaNoEnvioError(
                f"O servidor de e-mail nao aceitou o aviso {evento_id}."
            )
        # Registrado so depois do envio: se o worker cair no meio, o aviso
        # pode chegar duas vezes, mas nunca deixa de chegar.
        self.db.add(
            NotificacaoEnviada(
                evento_id=evento_id,
                tipo=aviso["tipo"],
                destinatario=email.destinatario[:100],
                assunto=email.assunto[:200],
            )
        )
        try:
            self.db.commit()
        except IntegrityError:
            # Outro worker enviou o mesmo aviso ao mesmo tempo.
            self.db.rollback()
            return "repetido"
        return "enviado"

    def _ja_enviado(self, evento_id: uuid.UUID) -> bool:
        return (
            self.db.query(NotificacaoEnviada.id)
            .filter(NotificacaoEnviada.evento_id == evento_id)
            .first()
            is not None
        )
