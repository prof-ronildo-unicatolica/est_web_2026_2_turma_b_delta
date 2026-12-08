from __future__ import annotations

import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)
from pymongo.errors import PyMongoError
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_current_user
from app.core.config import settings
from app.core.database import get_db, get_mongo_db
from app.models.reserva import StatusReserva
from app.repositories.reserva_repository import HospedeRepository
from app.schemas.reserva import (
    AvaliacaoCreateSchema,
    AvaliacaoResponseSchema,
    CancelamentoPreviaSchema,
    ReservaCreateSchema,
    ReservaOrcamentoSchema,
    ReservaResponseSchema,
    ReservaStatusSchema,
)
from app.services import outbox_service
from app.services.comprovante_reserva import gerar_comprovante
from app.services.reserva_service import PedidoReserva, ReservaService

router = APIRouter(prefix="/reservas", tags=["Reservas"])


def _pedido(payload: ReservaCreateSchema) -> PedidoReserva:
    return PedidoReserva(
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
    )


@router.post("/orcamento", response_model=ReservaOrcamentoSchema)
def orcar_reserva(
    payload: ReservaCreateSchema,
    db: Session = Depends(get_db),
    _usuario=Depends(get_current_user),
):
    orcamento = ReservaService(db).cotar(_pedido(payload))
    return {"valor_total": orcamento.total, "detalhamento_preco": orcamento.detalhamento}


@router.get("/auditoria")
async def listar_auditoria(
    reserva_id: uuid.UUID | None = None,
    limite: int = Query(default=50, ge=1, le=100),
    _admin=Depends(get_current_admin),
    mongo=Depends(get_mongo_db),
):
    filtro = {"reserva_id": str(reserva_id)} if reserva_id else {}
    try:
        consulta = mongo.historico_auditoria.find(filtro, {"_id": 0})
        consulta = consulta.sort([("registrado_em", -1), ("_id", -1)])
        return await consulta.limit(limite).to_list(length=limite)
    except PyMongoError as erro:
        raise HTTPException(503, "Auditoria temporariamente indisponível.") from erro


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
        pedido=_pedido(payload),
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


@router.get(
    "/{reserva_id}/comprovante",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def baixar_comprovante(
    reserva_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    reserva = ReservaService(db).buscar_do_usuario(
        reserva_id, usuario_atual.id, usuario_atual.is_admin
    )
    if reserva.status != StatusReserva.CONFIRMADA:
        raise HTTPException(
            status_code=409,
            detail="O comprovante está disponível para reservas confirmadas.",
        )

    return Response(
        gerar_comprovante(reserva),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="comprovante-{reserva_id}.pdf"',
            "Cache-Control": "private, no-store",
        },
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


@router.get(
    "/{reserva_id}/cancelamento",
    response_model=CancelamentoPreviaSchema,
    summary="Mostra multa e reembolso de cancelar agora, sem cancelar",
)
def previa_do_cancelamento(
    reserva_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario_atual=Depends(get_current_user),
):
    return ReservaService(db).previa_cancelamento(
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
