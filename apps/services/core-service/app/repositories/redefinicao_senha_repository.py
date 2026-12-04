import uuid
from datetime import datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.redefinicao_senha import TokenRedefinicaoSenha


class TokenRedefinicaoSenhaRepository:
    """Nao faz commit: quem chama decide a transacao."""

    def __init__(self, db: Session):
        self.db = db

    def criar(
        self, usuario_id: uuid.UUID, token_hash: str, expira_em: datetime
    ) -> TokenRedefinicaoSenha:
        token = TokenRedefinicaoSenha(
            usuario_id=usuario_id, token_hash=token_hash, expira_em=expira_em
        )
        self.db.add(token)
        return token

    def get_valido(self, token_hash: str, agora: datetime) -> TokenRedefinicaoSenha | None:
        return (
            self.db.query(TokenRedefinicaoSenha)
            .filter(
                TokenRedefinicaoSenha.token_hash == token_hash,
                TokenRedefinicaoSenha.usado_em.is_(None),
                TokenRedefinicaoSenha.expira_em > agora,
            )
            .first()
        )

    def invalidar_do_usuario(self, usuario_id: uuid.UUID, agora: datetime) -> None:
        """Marca como usados todos os links ainda abertos do usuario."""
        self.db.execute(
            update(TokenRedefinicaoSenha)
            .where(
                TokenRedefinicaoSenha.usuario_id == usuario_id,
                TokenRedefinicaoSenha.usado_em.is_(None),
            )
            .values(usado_em=agora)
        )
