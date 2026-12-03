from __future__ import annotations

import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    Query,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.repositories.reserva_repository import HospedeRepository
from app.schemas.reserva import (
    AvaliacaoCreateSchema,
    AvaliacaoResponseSchema,
    ReservaCreateSchema,
    ReservaResponseSchema,
    ReservaStatusSchema,
)
from app.services import outbox_service
from app.services.reserva_service import PedidoReserva, ReservaService

router = APIRouter(prefix="/reservas", tags=["Reservas"])


@router.post(
    "",
    response_model=ReservaResponseSchema,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Solicita uma reserva (processada de forma assincrona)",
    description=(
        "Valida os dados, calcula o valor no servidor e grava a reserva como "
        "pendente. O worker confirma ou recusa depois; acompanhe pelo endereco "
        "do cabecalho Location (GET /reservas/{id}/status). Reenviar a mesma "
        "Idempotency-Key devolve a reserva ja criada em vez de criar outra."
    ),
)
def solicitar_reserva(
    payload: ReservaCreateSchema,
    response: Response,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=64
    ),
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    # Sem hospede_id, o servico usa o perfil de hospede do usuario logado.
    reserva = ReservaService(db).solicitar(
        usuario_id=usuario_atual.id,
        pedido=PedidoReserva(
            hospede_id=payload.hospede_id,
            quarto_id=payload.quarto_id,
            check_in=payload.check_in,
            check_out=payload.check_out,
            adultos=payload.adultos,
            criancas=payload.criancas,
            bebes=payload.bebes,
            berco=payload.berco,
            early_checkin=payload.early_checkin,
            late_checkout=payload.late_checkout,
            tipo_tarifa=payload.tipo_tarifa,
            servicos=tuple(
                (servico.servico_id, servico.quantidade) for servico in payload.servicos
            ),
        ),
        is_admin=usuario_atual.is_admin,
        chave_idempotencia=idempotency_key,
    )
    response.headers["Location"] = (
        f"{settings.API_V1_STR}/reservas/{reserva.id}/status"
    )
    # Publica depois de responder. Se o RabbitMQ estiver fora, a mensagem fica
    # no outbox e o worker de reservas reenvia quando o broker voltar.
    background_tasks.add_task(outbox_service.despachar_pendentes)
    return reserva


@router.get("", response_model=list[ReservaResponseSchema])
def listar_reservas(
    hospede_id: uuid.UUID | None = Query(default=None),
    quarto_id: uuid.UUID | None = Query(default=None),
    status_reserva: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    if not usuario_atual.is_admin:
        hospede = HospedeRepository(db).get_by_usuario_id(usuario_atual.id)
        if hospede is None:
            return []
        hospede_id = hospede.id

    return ReservaService(db).listar(
        hospede_id=hospede_id, quarto_id=quarto_id, status=status_reserva
    )


@router.get("/{reserva_id}", response_model=ReservaResponseSchema)
def buscar_reserva(
    reserva_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    return ReservaService(db).buscar_do_usuario(
        reserva_id, usuario_atual.id, usuario_atual.is_admin
    )


@router.get("/{reserva_id}/status", response_model=ReservaStatusSchema)
def consultar_status(
    reserva_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    return ReservaService(db).buscar_do_usuario(
        reserva_id, usuario_atual.id, usuario_atual.is_admin
    )


@router.patch("/{reserva_id}/cancelar", response_model=ReservaResponseSchema)
def cancelar_reserva(
    reserva_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    service = ReservaService(db)
    service.buscar_do_usuario(reserva_id, usuario_atual.id, usuario_atual.is_admin)
    reserva = service.cancelar(reserva_id)
    background_tasks.add_task(outbox_service.despachar_pendentes)
    return reserva


@router.post(
    "/{reserva_id}/avaliacao",
    response_model=AvaliacaoResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
def avaliar_reserva(
    reserva_id: uuid.UUID,
    payload: AvaliacaoCreateSchema,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    return ReservaService(db).avaliar(
        reserva_id=reserva_id,
        usuario_id=usuario_atual.id,
        nota=payload.nota,
        comentario=payload.comentario,
    )


@router.get("/{reserva_id}/avaliacao", response_model=AvaliacaoResponseSchema)
def buscar_avaliacao(
    reserva_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    return ReservaService(db).buscar_avaliacao(
        reserva_id, usuario_atual.id, usuario_atual.is_admin
    )
