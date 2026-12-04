from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_current_user
from app.core.correio import enviar_email
from app.core.database import get_db
from app.schemas.usuario import (
    EsqueciSenhaRequest,
    LoginRequest,
    Mensagem,
    RedefinirSenhaRequest,
    RegisterRequest,
    RegistrationAccepted,
    Token,
    UsuarioPublic,
)
from app.services.auth_service import AuthService
from app.services.redefinicao_senha_service import RedefinicaoSenhaService

router = APIRouter(prefix="/auth", tags=["Autenticação"])


@router.post(
    "/register",
    response_model=RegistrationAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
):
    service = AuthService(db)

    service.registrar(
        nome=payload.nome,
        email=payload.email,
        senha=payload.senha,
    )

    # Status e corpo iguais para cadastro novo e e-mail já utilizado.
    return RegistrationAccepted()


@router.post("/login", response_model=Token)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    service = AuthService(db)

    usuario = service.autenticar(
        email=payload.email,
        senha=payload.senha,
    )

    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos",
        )

    return Token(
        access_token=service.gerar_token(usuario),
    )


@router.post(
    "/esqueci-senha",
    response_model=Mensagem,
    status_code=status.HTTP_202_ACCEPTED,
)
def esqueci_senha(
    payload: EsqueciSenhaRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    email = RedefinicaoSenhaService(db).solicitar(payload.email)
    if email is not None:
        # Envia depois da resposta: o tempo de resposta nao revela se a conta existe.
        background_tasks.add_task(
            enviar_email, email.destinatario, email.assunto, email.texto
        )
    # Mesma resposta para e-mail cadastrado ou nao.
    return Mensagem(
        message="Se o e-mail estiver cadastrado, enviaremos um link "
        "para criar uma nova senha."
    )


@router.post("/redefinir-senha", response_model=Mensagem)
def redefinir_senha(
    payload: RedefinirSenhaRequest,
    db: Session = Depends(get_db),
):
    RedefinicaoSenhaService(db).redefinir(payload.token, payload.nova_senha)
    return Mensagem(message="Senha alterada. Entre com a nova senha.")


@router.get("/me", response_model=UsuarioPublic)
def get_me(
    usuario_atual=Depends(get_current_user),
):
    return usuario_atual


@router.get("/admin/verificacao")
def somente_admin(
    admin=Depends(get_current_admin),
):
    return {
        "mensagem": f"Acesso administrativo concedido para {admin.nome}"
    }
