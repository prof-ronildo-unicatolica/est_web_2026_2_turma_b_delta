from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.outbox import MensagemOutbox
from app.models.reserva import agora_utc


class OutboxRepository:
    def __init__(self, db: Session):
        self.db = db

    def adicionar(
        self, fila: str, payload: dict, mensagem_id: uuid.UUID | None = None
    ) -> MensagemOutbox:
        """Inclui a mensagem na transacao atual; ela so existe se o commit acontecer."""
        mensagem = MensagemOutbox(
            fila=fila, payload=payload, mensagem_id=mensagem_id or uuid.uuid4()
        )
        self.db.add(mensagem)
        return mensagem

    def existe_pendente(self) -> bool:
        pendentes = self.db.query(MensagemOutbox).filter(
            MensagemOutbox.publicada_em.is_(None)
        )
        return self.db.query(pendentes.exists()).scalar()

    def proxima_pendente(self, mensagem_pk: int | None = None) -> MensagemOutbox | None:
        # SKIP LOCKED: dois despachantes ao mesmo tempo nao pegam a mesma mensagem,
        # e quem chama nunca fica parado esperando a trava de outro.
        consulta = select(MensagemOutbox).where(MensagemOutbox.publicada_em.is_(None))
        if mensagem_pk is not None:
            consulta = consulta.where(MensagemOutbox.id == mensagem_pk)
        return self.db.execute(
            consulta.order_by(MensagemOutbox.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()

    def listar_pendentes(self) -> list[MensagemOutbox]:
        return (
            self.db.query(MensagemOutbox)
            .filter(MensagemOutbox.publicada_em.is_(None))
            .order_by(MensagemOutbox.id)
            .all()
        )

    def marcar_publicada(self, mensagem: MensagemOutbox) -> None:
        mensagem.publicada_em = agora_utc()
        mensagem.tentativas += 1

    def registrar_falha(self, mensagem: MensagemOutbox, erro: str) -> None:
        mensagem.tentativas += 1
        mensagem.ultimo_erro = erro[:500]
