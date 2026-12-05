import asyncio
import json
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.core import rabbitmq, relogio
from app.models.hotel import Cidade, Hotel
from app.models.reserva import Hospede, Quarto, Reserva, StatusReserva
from app.workers.reserva_worker import tratar_liberacao

ROTA = "/api/v1/fila-espera"


def test_fila_avisa_apenas_quando_todas_as_noites_liberam(
    client, admin_client, db_session, criar_usuario, mensageria_falsa
):
    hospede = Hospede(nome="Titular", cpf="12345678901", email="titular@example.org")
    quarto = Quarto(
        hotel=Hotel(nome="Hotel Delta", cidade=Cidade(nome="Quixadá")),
        numero="101",
        tipo="standard",
        capacidade=2,
        adultos_inclusos=2,
        preco_diaria=Decimal("150.00"),
    )
    entrada = relogio.hoje() + timedelta(days=10)
    meio = entrada + timedelta(days=1)
    saida = meio + timedelta(days=1)
    anterior = Reserva(
        quarto=quarto,
        hospede=hospede,
        check_in=entrada,
        check_out=meio,
        status=StatusReserva.CONFIRMADA,
        valor_total=Decimal("150.00"),
        hospedes_quantidade=1,
    )
    posterior = Reserva(
        quarto=quarto,
        hospede=hospede,
        check_in=meio,
        check_out=saida,
        status=StatusReserva.CONFIRMADA,
        valor_total=Decimal("150.00"),
        hospedes_quantidade=1,
    )
    db_session.add_all([anterior, posterior])
    db_session.commit()
    _, titular = criar_usuario("fila@example.org")
    _, outro = criar_usuario("outro@example.org")
    pedido = {
        "quarto_id": str(quarto.id),
        "check_in": entrada.isoformat(),
        "check_out": saida.isoformat(),
    }

    assert client.get(ROTA).status_code == 401
    resposta = client.post(ROTA, json=pedido, headers=titular)
    assert resposta.status_code == 200, resposta.text
    inscricao = resposta.json()
    assert inscricao["notificado_em"] is None
    assert client.post(ROTA, json=pedido, headers=titular).json() == inscricao
    assert client.get(ROTA, headers=outro).json() == []
    rota_inscricao = f"{ROTA}/{inscricao['id']}"
    assert client.delete(rota_inscricao, headers=outro).status_code == 404

    def cancelar_e_entregar(reserva):
        cancelada = client.patch(
            f"/api/v1/reservas/{reserva.id}/cancelar", headers=admin_client.headers
        )
        assert cancelada.status_code == 200, cancelada.text
        evento = next(
            item["corpo"]
            for item in mensageria_falsa
            if item["fila"] == rabbitmq.FILA_QUARTO_LIBERADO
            and item["corpo"]["reserva_id"] == str(reserva.id)
        )
        mensagem = SimpleNamespace(body=json.dumps(evento).encode(), ack=AsyncMock())
        asyncio.run(tratar_liberacao(mensagem))
        mensagem.ack.assert_awaited_once()
        return mensagem

    cancelar_e_entregar(anterior)
    assert client.get(ROTA, headers=titular).json()[0]["notificado_em"] is None
    mensagem = cancelar_e_entregar(posterior)
    atualizada = client.get(ROTA, headers=titular).json()[0]
    assert atualizada["notificado_em"] is not None

    asyncio.run(tratar_liberacao(mensagem))
    assert client.get(ROTA, headers=titular).json() == [atualizada]
    assert client.post(ROTA, json=pedido, headers=outro).status_code == 409
    assert client.delete(rota_inscricao, headers=titular).status_code == 204
    assert client.get(ROTA, headers=titular).json() == []
