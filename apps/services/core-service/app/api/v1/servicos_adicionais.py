from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.database import get_db
from app.schemas.tarifa import (
    ServicoAdicionalCreateSchema,
    ServicoAdicionalResponseSchema,
)
from app.services.tarifa_service import ServicoAdicionalService

router = APIRouter(prefix="/servicos-adicionais", tags=["Servicos adicionais"])


@router.post(
    "",
    response_model=ServicoAdicionalResponseSchema,
    status_code=status.HTTP_201_CREATED,
)
def criar_servico(
    payload: ServicoAdicionalCreateSchema,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return ServicoAdicionalService(db).criar(
        nome=payload.nome, preco=payload.preco, cobranca=payload.cobranca
    )


@router.get("", response_model=list[ServicoAdicionalResponseSchema])
def listar_servicos(db: Session = Depends(get_db)):
    return ServicoAdicionalService(db).listar()


@router.get("/admin", response_model=list[ServicoAdicionalResponseSchema])
def listar_servicos_admin(
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    return ServicoAdicionalService(db).listar(apenas_ativos=False)


@router.delete("/{servico_id}", status_code=status.HTTP_204_NO_CONTENT)
def desativar_servico(
    servico_id: uuid.UUID,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    ServicoAdicionalService(db).desativar(servico_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
