"""Esqueci minha senha: link de uso unico, valido por poucos minutos."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.reserva import agora_utc
from app.repositories.redefinicao_senha_repository import (
    TokenRedefinicaoSenhaRepository,
)
from app.repositories.usuario_repository import UsuarioRepository


class LinkDeRedefinicaoInvalidoError(Exception):
    pass


@dataclass(frozen=True)
class EmailDeRedefinicao:
    destinatario: str
    assunto: str
    texto: str


def hash_do_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class RedefinicaoSenhaService:
    def __init__(self, db: Session):
        self.db = db
        self.usuarios = UsuarioRepository(db)
        self.tokens = TokenRedefinicaoSenhaRepository(db)

    def solicitar(self, email: str) -> EmailDeRedefinicao | None:
        """Gera o link e devolve o e-mail a enviar, ou None se a conta nao existe.

        A rota responde igual nos dois casos para nao revelar quem tem conta.
        """
        usuario = self.usuarios.get_by_email(email)
        if usuario is None:
            return None
        agora = agora_utc()
        # Pedir de novo invalida o link anterior: so o mais recente funciona.
        self.tokens.invalidar_do_usuario(usuario.id, agora)
        token = secrets.token_urlsafe(32)
        minutos = settings.REDEFINICAO_SENHA_MINUTOS
        self.tokens.criar(
            usuario.id, hash_do_token(token), agora + timedelta(minutes=minutos)
        )
        self.db.commit()
        link = f"{settings.FRONTEND_URL.rstrip('/')}/?redefinir={token}"
        return EmailDeRedefinicao(
            destinatario=usuario.email,
            assunto="Redefinição de senha - Rede Hoteleira",
            texto=(
                f"Olá, {usuario.nome}.\n\n"
                "Recebemos um pedido para redefinir a senha da sua conta. "
                f"Use o link abaixo em até {minutos} minutos:\n\n{link}\n\n"
                "Se não foi você, ignore este e-mail: sua senha continua a mesma."
            ),
        )

    def redefinir(self, token: str, nova_senha: str) -> None:
        agora = agora_utc()
        registro = self.tokens.get_valido(hash_do_token(token), agora)
        usuario = registro and self.usuarios.get_by_id(registro.usuario_id)
        if not usuario:
            raise LinkDeRedefinicaoInvalidoError(
                "Link invalido ou expirado. Peca um novo em 'Esqueci minha senha'."
            )
        usuario.senha_hash = hash_password(nova_senha)
        self.tokens.invalidar_do_usuario(usuario.id, agora)
        self.db.commit()
