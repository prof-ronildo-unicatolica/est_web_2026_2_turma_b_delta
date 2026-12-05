import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.services.fila_espera_service import FilaEsperaService

router = APIRouter(prefix="/fila-espera", tags=["Fila de espera"])


class InscricaoPedido(BaseModel):
    quarto_id: uuid.UUID
    check_in: date
    check_out: date


class InscricaoResposta(InscricaoPedido):
    id: uuid.UUID
    hotel: str
    cidade: str
    quarto: str
    notificado_em: datetime | None


def apresentar(inscricao):
    quarto = inscricao.quarto
    return InscricaoResposta(
        id=inscricao.id,
        quarto_id=inscricao.quarto_id,
        check_in=inscricao.check_in,
        check_out=inscricao.check_out,
        hotel=quarto.hotel.nome,
        cidade=quarto.hotel.cidade.nome,
        quarto=quarto.numero,
        notificado_em=inscricao.notificado_em,
    )


@router.get("", response_model=list[InscricaoResposta])
def listar(db: Session = Depends(get_db), usuario=Depends(get_current_user)):
    return [
        apresentar(inscricao) for inscricao in FilaEsperaService(db).listar(usuario.id)
    ]


@router.post("", response_model=InscricaoResposta)
def inscrever(
    pedido: InscricaoPedido,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    return apresentar(
        FilaEsperaService(db).inscrever(usuario.id, **pedido.model_dump())
    )


@router.delete("/{inscricao_id}", status_code=204, response_class=Response)
def remover(
    inscricao_id: uuid.UUID,
    db: Session = Depends(get_db),
    usuario=Depends(get_current_user),
):
    FilaEsperaService(db).remover(usuario.id, inscricao_id)
