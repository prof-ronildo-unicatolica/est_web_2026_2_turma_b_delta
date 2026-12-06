import os
import uuid
from contextlib import asynccontextmanager
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Set a local-only key before importing the app in tests.
os.environ.setdefault("SECRET_KEY", "pytest-only-not-for-production-32chars")
os.environ.setdefault("POSTGRES_USER", "pytest")
os.environ.setdefault("POSTGRES_PASSWORD", "pytest-only")
os.environ.setdefault("MONGODB_URL", "mongodb://localhost")
os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost/")

from app.core import database, rabbitmq  # noqa: E402
from app.core.armazenamento_fotos import get_armazenamento_fotos  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.tutorial import Base  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402
from app.services.pagamento import GatewayPagamentoSimulado  # noqa: E402
from app.services.processamento_reserva import processar_solicitacao  # noqa: E402

# Banco SQLite em arquivo temporario para os testes
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def mensageria_falsa(monkeypatch):
    """Troca o RabbitMQ por uma lista em memoria e aponta o despachante do
    outbox (que abre sessoes proprias) para o banco de teste."""
    publicadas = []

    @asynccontextmanager
    async def abrir_publicador_falso():
        async def publicar(fila, corpo, message_id=None):
            publicadas.append({"fila": fila, "corpo": corpo, "message_id": message_id})

        yield publicar

    monkeypatch.setattr(rabbitmq, "abrir_publicador", abrir_publicador_falso)
    monkeypatch.setattr(database, "SessionLocal", TestingSessionLocal)
    return publicadas


class ArmazenamentoEmMemoria:
    """Faz o papel do GridFS (MongoDB) nos testes."""

    def __init__(self):
        self.arquivos: dict[str, bytes] = {}

    def salvar(self, dados: bytes, nome: str, metadados: dict) -> str:
        arquivo_id = uuid.uuid4().hex
        self.arquivos[arquivo_id] = dados
        return arquivo_id

    def ler(self, arquivo_id: str) -> bytes | None:
        return self.arquivos.get(arquivo_id)

    def apagar(self, arquivo_id: str) -> None:
        self.arquivos.pop(arquivo_id, None)


@pytest.fixture(autouse=True)
def armazenamento_fotos():
    """Fotos em memoria no lugar do MongoDB: nenhum teste depende dele."""
    armazenamento = ArmazenamentoEmMemoria()
    app.dependency_overrides[get_armazenamento_fotos] = lambda: armazenamento
    yield armazenamento
    app.dependency_overrides.pop(get_armazenamento_fotos, None)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        # Cada requisicao enxerga o que o worker e o despachante gravaram
        # por outras sessoes, como aconteceria com uma sessao nova.
        db_session.expire_all()
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    # Desativamos raise_server_exceptions para validar retornos de erro 500
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def admin_client(db_session):
    admin = Usuario(
        nome="Admin de Teste",
        email="joao@teste.com",
        senha_hash=hash_password("senha-fixture-administrador"),
        is_admin=True,
    )
    db_session.add(admin)
    db_session.commit()
    def override_get_db():
        db_session.expire_all()
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as client:
        client.headers.update(
            {"Authorization": f"Bearer {create_access_token(str(admin.id))}"}
        )
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def criar_usuario(db_session):
    def criar(email: str, nome: str = "Conta de Teste", is_admin: bool = False):
        usuario = Usuario(
            nome=nome,
            email=email,
            senha_hash=hash_password("senha-fixture-usuario"),
            is_admin=is_admin,
        )
        db_session.add(usuario)
        db_session.commit()
        return usuario, {
            "Authorization": f"Bearer {create_access_token(str(usuario.id))}"
        }

    return criar


@pytest.fixture
def processar_fila(mensageria_falsa, db_session):
    """Faz o papel do worker: processa as solicitacoes publicadas ainda nao lidas."""
    lidas = set()

    def processar(gateway=None):
        gateway = gateway or GatewayPagamentoSimulado(
            limite_aprovacao=Decimal("20000.00")
        )
        resultados = []
        for indice, mensagem in enumerate(list(mensageria_falsa)):
            if mensagem["fila"] != rabbitmq.FILA_SOLICITACOES_RESERVA:
                continue
            if indice in lidas:
                continue
            lidas.add(indice)
            with TestingSessionLocal() as db:
                resultados.append(
                    processar_solicitacao(
                        db,
                        uuid.UUID(mensagem["corpo"]["reserva_id"]),
                        gateway,
                        esperar=lambda _segundos: None,
                    )
                )
        db_session.expire_all()
        return resultados

    return processar
