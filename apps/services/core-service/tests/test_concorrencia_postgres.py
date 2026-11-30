"""Cenario concorrente no PostgreSQL de verdade.

O SQLite dos outros testes nao tem trava de linha nem a restricao EXCLUDE,
entao estes testes so rodam quando TEST_POSTGRES_URL aponta para um banco
descartavel (o nome precisa conter "teste": o schema e apagado e recriado).
Exemplo com Docker:

  docker run --rm -d --name pg-teste -e POSTGRES_USER=teste -e POSTGRES_PASSWORD=teste -e POSTGRES_DB=reservas_teste -p 127.0.0.1:55432:5432 postgres:16-alpine
  TEST_POSTGRES_URL=postgresql://teste:teste@127.0.0.1:55432/reservas_teste pytest tests/test_concorrencia_postgres.py -v
"""

import os
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core import relogio
from app.models.hotel import Cidade, Hotel
from app.models.usuario import Usuario
from app.repositories.reserva_repository import QuartoRepository, ReservaRepository
from app.services.processamento_reserva import processar_solicitacao
from app.services.reserva_service import (
    HospedeService,
    PedidoReserva,
    QuartoService,
    ReservaService,
)

URL = os.environ.get("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not URL, reason="defina TEST_POSTGRES_URL para rodar no PostgreSQL"
)

RAIZ_DO_SERVICO = Path(__file__).resolve().parents[1]
CHECK_IN = relogio.hoje() + timedelta(days=10)
CHECK_OUT = CHECK_IN + timedelta(days=3)
PEDIDOS_SIMULTANEOS = 8


class GatewayAprovaDevagar:
    """Aprova com um pequeno atraso, para alargar a janela da corrida."""

    def cobrar(self, referencia, valor):
        time.sleep(0.05)
        return f"PAG-{referencia[:8]}"


@pytest.fixture
def verificacao_lenta(monkeypatch):
    """Pausa entre "o quarto esta livre?" e a gravacao: sem protecao, todos os
    pedidos simultaneos veriam o quarto livre e seriam confirmados."""
    verificar = ReservaRepository.existe_conflito

    def verificar_e_esperar(self, *args, **kwargs):
        resultado = verificar(self, *args, **kwargs)
        time.sleep(0.2)
        return resultado

    monkeypatch.setattr(ReservaRepository, "existe_conflito", verificar_e_esperar)


@pytest.fixture(scope="module")
def Sessao():
    url = make_url(URL)
    if "teste" not in (url.database or ""):
        pytest.fail("Use um banco descartavel com 'teste' no nome: o schema e apagado.")
    motor = create_engine(url, pool_size=PEDIDOS_SIMULTANEOS + 2)
    with motor.begin() as conexao:
        conexao.execute(text("DROP SCHEMA public CASCADE"))
        conexao.execute(text("CREATE SCHEMA public"))
    # Aplica as migracoes reais, inclusive a restricao EXCLUDE da 005.
    ambiente = {
        **os.environ,
        "POSTGRES_SERVER": url.host,
        "POSTGRES_PORT": str(url.port or 5432),
        "POSTGRES_USER": url.username,
        "POSTGRES_PASSWORD": url.password,
        "POSTGRES_DB": url.database,
    }
    migracao = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=RAIZ_DO_SERVICO,
        env=ambiente,
        capture_output=True,
        text=True,
    )
    assert migracao.returncode == 0, migracao.stderr
    yield sessionmaker(bind=motor, autoflush=False)
    motor.dispose()


def criar_quarto(Sessao) -> uuid.UUID:
    with Sessao() as db:
        cidade = Cidade(nome=f"Cidade {uuid.uuid4().hex[:8]}")
        hotel = Hotel(nome="Hotel Delta", cidade=cidade)
        db.add_all([cidade, hotel])
        db.commit()
        return QuartoService(db).criar(
            hotel_id=hotel.id,
            numero="101",
            tipo="standard",
            capacidade=2,
            preco_diaria=Decimal("150.00"),
        ).id


def criar_hospedes(Sessao, quantidade: int) -> list[uuid.UUID]:
    ids = []
    with Sessao() as db:
        for _ in range(quantidade):
            sufixo = uuid.uuid4().hex[:10]
            usuario = Usuario(nome=sufixo, email=f"{sufixo}@teste.com", senha_hash="x")
            db.add(usuario)
            db.commit()
            hospede = HospedeService(db).criar(
                nome="Hospede de Teste",
                cpf=f"{uuid.uuid4().int % 10**11:011d}",
                email=usuario.email,
                telefone=None,
                usuario_id=usuario.id,
            )
            ids.append(hospede.id)
    return ids


def solicitar(Sessao, quarto_id, hospede_id, check_in=CHECK_IN, check_out=CHECK_OUT):
    with Sessao() as db:
        return ReservaService(db).solicitar(
            usuario_id=uuid.uuid4(),
            pedido=PedidoReserva(
                hospede_id=hospede_id,
                quarto_id=quarto_id,
                check_in=check_in,
                check_out=check_out,
            ),
            is_admin=True,
        ).id


def processar_ao_mesmo_tempo(Sessao, reserva_ids) -> list[str]:
    largada = threading.Barrier(len(reserva_ids))

    def processar(reserva_id):
        with Sessao() as db:
            largada.wait()
            return processar_solicitacao(
                db, reserva_id, GatewayAprovaDevagar(), esperar=lambda _s: None
            )

    with ThreadPoolExecutor(max_workers=len(reserva_ids)) as executor:
        return list(executor.map(processar, reserva_ids))


def confirmadas_no_quarto(Sessao, quarto_id) -> int:
    with Sessao() as db:
        return db.execute(
            text(
                "SELECT count(*) FROM reservas "
                "WHERE quarto_id = :quarto AND status = 'confirmada'"
            ),
            {"quarto": quarto_id},
        ).scalar()


def test_pedidos_simultaneos_para_o_mesmo_quarto_confirmam_so_um(
    Sessao, verificacao_lenta
):
    quarto_id = criar_quarto(Sessao)
    hospedes = criar_hospedes(Sessao, PEDIDOS_SIMULTANEOS)
    reservas = [solicitar(Sessao, quarto_id, hospede) for hospede in hospedes]

    resultados = processar_ao_mesmo_tempo(Sessao, reservas)

    assert resultados.count("confirmada") == 1
    assert resultados.count("sem_vaga") == PEDIDOS_SIMULTANEOS - 1
    assert confirmadas_no_quarto(Sessao, quarto_id) == 1


def test_sem_a_trava_do_quarto_a_restricao_do_banco_ainda_impede_overbooking(
    Sessao, verificacao_lenta, monkeypatch
):
    # Simula um processo que esqueceu de travar o quarto: sobra a restricao EXCLUDE.
    monkeypatch.setattr(QuartoRepository, "bloquear", lambda self, quarto_id: None)
    quarto_id = criar_quarto(Sessao)
    hospedes = criar_hospedes(Sessao, PEDIDOS_SIMULTANEOS)
    reservas = [solicitar(Sessao, quarto_id, hospede) for hospede in hospedes]

    resultados = processar_ao_mesmo_tempo(Sessao, reservas)

    assert resultados.count("confirmada") == 1
    assert resultados.count("sem_vaga") == PEDIDOS_SIMULTANEOS - 1
    assert confirmadas_no_quarto(Sessao, quarto_id) == 1


def test_quartos_diferentes_nao_bloqueiam_um_ao_outro(Sessao):
    quartos = [criar_quarto(Sessao) for _ in range(4)]
    hospedes = criar_hospedes(Sessao, 4)
    reservas = [
        solicitar(Sessao, quarto, hospede)
        for quarto, hospede in zip(quartos, hospedes)
    ]

    assert processar_ao_mesmo_tempo(Sessao, reservas) == ["confirmada"] * 4


def test_banco_recusa_confirmadas_sobrepostas_mas_aceita_periodos_encostados(Sessao):
    quarto_id = criar_quarto(Sessao)
    primeiro, segundo, terceiro = criar_hospedes(Sessao, 3)
    base = solicitar(Sessao, quarto_id, primeiro)
    sobreposta = solicitar(
        Sessao, quarto_id, segundo, CHECK_IN + timedelta(days=2), CHECK_OUT
    )
    encostada = solicitar(
        Sessao, quarto_id, terceiro, CHECK_OUT, CHECK_OUT + timedelta(days=2)
    )
    confirmar = text("UPDATE reservas SET status = 'confirmada' WHERE id = :id")

    with Sessao() as db:
        db.execute(confirmar, {"id": base})
        db.commit()
        # O check-out de uma no dia do check-in da outra nao e sobreposicao.
        db.execute(confirmar, {"id": encostada})
        db.commit()
        with pytest.raises(IntegrityError, match="ex_reservas_quarto_sem_sobreposicao"):
            db.execute(confirmar, {"id": sobreposta})
            db.commit()


def test_mesma_chave_de_idempotencia_em_paralelo_cria_uma_reserva_so(Sessao):
    quarto_id = criar_quarto(Sessao)
    (hospede_id,) = criar_hospedes(Sessao, 1)
    largada = threading.Barrier(4)

    def pedir(_):
        with Sessao() as db:
            largada.wait()
            return ReservaService(db).solicitar(
                usuario_id=uuid.uuid4(),
                pedido=PedidoReserva(
                    hospede_id=hospede_id,
                    quarto_id=quarto_id,
                    check_in=CHECK_IN,
                    check_out=CHECK_OUT,
                ),
                is_admin=True,
                chave_idempotencia="clique-duplo",
            ).id

    with ThreadPoolExecutor(max_workers=4) as executor:
        ids = list(executor.map(pedir, range(4)))

    assert len(set(ids)) == 1
    with Sessao() as db:
        total = db.execute(
            text("SELECT count(*) FROM reservas WHERE hospede_id = :h"),
            {"h": hospede_id},
        ).scalar()
    assert total == 1
