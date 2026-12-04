import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from app.core import relogio
from app.models.reserva import Reserva
from app.services.precificacao import fim_da_estadia, inicio_da_estadia

HOJE = relogio.hoje()
CHECK_IN = HOJE + timedelta(days=10)
CHECK_OUT = CHECK_IN + timedelta(days=3)


@pytest.fixture(autouse=True)
def autenticar_como_admin(client, admin_client):
    client.headers.update(admin_client.headers)


@pytest.fixture
def cenario(client):
    cidade = client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()
    hotel = client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Delta", "cidade_id": cidade["id"]}
    ).json()
    quarto = client.post(
        "/api/v1/quartos",
        json={
            "hotel_id": hotel["id"],
            "numero": "101",
            "tipo": "standard",
            "capacidade": 2,
            "preco_diaria": "150.00",
        },
    ).json()
    hospede = client.post(
        "/api/v1/hospedes",
        json={"nome": "Joao Victor", "cpf": "12345678901", "email": "joao@teste.com"},
    ).json()
    return {"quarto": quarto, "hospede": hospede}


def reservar(client, cenario, headers=None, **campos):
    resposta = client.post(
        "/api/v1/reservas",
        json={
            "hospede_id": cenario["hospede"]["id"],
            "quarto_id": cenario["quarto"]["id"],
            "check_in": CHECK_IN.isoformat(),
            "check_out": CHECK_OUT.isoformat(),
            **campos,
        },
        headers=headers,
    )
    assert resposta.status_code == 202
    return resposta.json()


def cancelar(client, reserva_id):
    return client.patch(f"/api/v1/reservas/{reserva_id}/cancelar")


def congelar_relogio(monkeypatch, momento):
    monkeypatch.setattr(relogio, "agora", lambda: momento)


def avaliar(client, reserva_id, headers=None, nota=5):
    return client.post(
        f"/api/v1/reservas/{reserva_id}/avaliacao",
        json={"nota": nota, "comentario": "Quarto limpo e equipe atenciosa."},
        headers=headers,
    )


def test_cancelar_pedido_ainda_na_fila_nao_cobra_nada(
    client, cenario, processar_fila, mensageria_falsa
):
    reserva = reservar(client, cenario)

    resposta = cancelar(client, reserva["id"])

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["status"] == "cancelada"
    assert Decimal(corpo["valor_multa"]) == Decimal(corpo["valor_reembolso"]) == 0
    # O worker recebe a mensagem depois e simplesmente a ignora.
    assert processar_fila() == ["ignorada"]
    eventos = [
        m["corpo"]["evento"]
        for m in mensageria_falsa
        if m["fila"] == "auditoria-reservas"
    ]
    assert eventos[-1] == "RESERVA_CANCELADA"


def test_reembolsavel_cancelada_com_mais_de_48h_e_gratuita(
    client, cenario, processar_fila
):
    reserva = reservar(client, cenario)
    processar_fila()

    corpo = cancelar(client, reserva["id"]).json()

    assert corpo["status"] == "cancelada"
    assert Decimal(corpo["valor_multa"]) == Decimal("0.00")
    assert Decimal(corpo["valor_reembolso"]) == Decimal("450.00")


def test_reembolsavel_cancelada_com_menos_de_48h_paga_uma_diaria(
    client, cenario, processar_fila, monkeypatch
):
    reserva = reservar(client, cenario)
    processar_fila()
    congelar_relogio(monkeypatch, inicio_da_estadia(CHECK_IN) - timedelta(hours=47))

    corpo = cancelar(client, reserva["id"]).json()

    assert Decimal(corpo["valor_multa"]) == Decimal("150.00")
    assert Decimal(corpo["valor_reembolso"]) == Decimal("300.00")


def test_nao_reembolsavel_retem_o_valor_inteiro(client, cenario, processar_fila):
    reserva = reservar(client, cenario, tipo_tarifa="nao_reembolsavel")
    assert Decimal(reserva["valor_total"]) == Decimal("405.00")
    processar_fila()

    corpo = cancelar(client, reserva["id"]).json()

    assert Decimal(corpo["valor_multa"]) == Decimal("405.00")
    assert Decimal(corpo["valor_reembolso"]) == Decimal("0.00")


def test_evento_de_cancelamento_leva_multa_e_reembolso(
    client, cenario, processar_fila, monkeypatch, mensageria_falsa
):
    reserva = reservar(client, cenario)
    processar_fila()
    congelar_relogio(monkeypatch, inicio_da_estadia(CHECK_IN) - timedelta(hours=10))

    cancelar(client, reserva["id"])

    evento = [
        m["corpo"]
        for m in mensageria_falsa
        if m["fila"] == "auditoria-reservas"
        and m["corpo"]["evento"] == "RESERVA_CANCELADA"
    ][0]
    assert evento["status_anterior"] == "confirmada"
    assert evento["dados"] == {
        "tipo_tarifa": "reembolsavel",
        "multa": "150.00",
        "reembolso": "300.00",
    }


def previa(client, reserva_id, headers=None):
    return client.get(f"/api/v1/reservas/{reserva_id}/cancelamento", headers=headers)


def test_previa_mostra_a_multa_sem_cancelar(
    client, cenario, processar_fila, monkeypatch
):
    reserva = reservar(client, cenario)
    processar_fila()
    congelar_relogio(monkeypatch, inicio_da_estadia(CHECK_IN) - timedelta(hours=47))

    resposta = previa(client, reserva["id"])

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["pode_cancelar"] is True
    assert corpo["motivo"] is None
    assert Decimal(corpo["valor_multa"]) == Decimal("150.00")
    assert Decimal(corpo["valor_reembolso"]) == Decimal("300.00")
    assert corpo["cancelamento_gratuito_ate"] is not None
    # A previa nao muda nada: a reserva continua confirmada e o valor e o mesmo
    # que o cancelamento de verdade cobra.
    assert client.get(f"/api/v1/reservas/{reserva['id']}").json()["status"] == "confirmada"
    assert Decimal(cancelar(client, reserva["id"]).json()["valor_multa"]) == Decimal(
        "150.00"
    )


def test_previa_gratuita_e_nao_reembolsavel(client, cenario, processar_fila):
    reembolsavel = reservar(client, cenario)
    nao_reembolsavel = reservar(
        client,
        cenario,
        tipo_tarifa="nao_reembolsavel",
        check_in=(CHECK_OUT + timedelta(days=1)).isoformat(),
        check_out=(CHECK_OUT + timedelta(days=2)).isoformat(),
    )
    processar_fila()

    gratuita = previa(client, reembolsavel["id"]).json()
    retida = previa(client, nao_reembolsavel["id"]).json()

    assert Decimal(gratuita["valor_multa"]) == 0
    assert Decimal(gratuita["valor_reembolso"]) == Decimal("450.00")
    assert retida["cancelamento_gratuito_ate"] is None
    assert Decimal(retida["valor_multa"]) == Decimal(nao_reembolsavel["valor_total"])
    assert Decimal(retida["valor_reembolso"]) == 0


def test_previa_explica_quando_nao_pode_cancelar(
    client, cenario, processar_fila, monkeypatch
):
    reserva = reservar(client, cenario)
    processar_fila()
    congelar_relogio(monkeypatch, inicio_da_estadia(CHECK_IN) + timedelta(hours=1))

    corpo = previa(client, reserva["id"]).json()

    assert corpo["pode_cancelar"] is False
    assert "check-in" in corpo["motivo"]
    assert Decimal(corpo["valor_multa"]) == Decimal(corpo["valor_reembolso"]) == 0


def test_previa_de_reserva_de_outra_pessoa_returns_404(
    client, cenario, criar_usuario
):
    reserva = reservar(client, cenario)
    _, cabecalho = criar_usuario("curioso@teste.com")

    assert previa(client, reserva["id"], headers=cabecalho).status_code == 404


def test_nao_cancela_depois_do_horario_de_check_in(
    client, cenario, processar_fila, monkeypatch
):
    reserva = reservar(client, cenario)
    processar_fila()
    congelar_relogio(monkeypatch, inicio_da_estadia(CHECK_IN) + timedelta(hours=1))

    assert cancelar(client, reserva["id"]).status_code == 409


def test_nao_cancela_durante_o_processamento_do_pagamento(
    client, cenario, db_session
):
    reserva = reservar(client, cenario)
    db_session.query(Reserva).filter(Reserva.id == uuid.UUID(reserva["id"])).update(
        {"status": "processando"}
    )
    db_session.commit()

    resposta = cancelar(client, reserva["id"])

    assert resposta.status_code == 409
    assert "processamento" in resposta.json()["detail"]


def test_nao_cancela_duas_vezes(client, cenario):
    reserva = reservar(client, cenario)
    assert cancelar(client, reserva["id"]).status_code == 200
    assert cancelar(client, reserva["id"]).status_code == 409


def test_cancelamento_libera_o_quarto(client, cenario, processar_fila):
    reserva = reservar(client, cenario)
    processar_fila()
    cancelar(client, reserva["id"])

    reservar(client, cenario)
    assert processar_fila() == ["confirmada"]


@pytest.fixture
def estadia_da_maria(client, cenario, criar_usuario, processar_fila):
    """Reserva de uma hospede comum (nao admin), ja confirmada."""
    _, cabecalho = criar_usuario("maria@teste.com", "Maria")
    hospede = client.post(
        "/api/v1/hospedes",
        json={"nome": "Maria Sharon", "cpf": "98765432100", "email": "maria@teste.com"},
        headers=cabecalho,
    ).json()
    reserva = reservar(
        client, {**cenario, "hospede": hospede}, headers=cabecalho
    )
    processar_fila()
    return reserva, cabecalho


def test_avaliacao_so_fica_disponivel_depois_do_check_out(
    client, estadia_da_maria, monkeypatch
):
    reserva, cabecalho = estadia_da_maria
    assert avaliar(client, reserva["id"], cabecalho).status_code == 409

    congelar_relogio(monkeypatch, fim_da_estadia(CHECK_OUT) + timedelta(minutes=1))
    resposta = avaliar(client, reserva["id"], cabecalho, nota=4)

    assert resposta.status_code == 201
    assert resposta.json()["nota"] == 4
    salva = client.get(f"/api/v1/reservas/{reserva['id']}/avaliacao", headers=cabecalho)
    assert salva.status_code == 200
    assert salva.json()["reserva_id"] == reserva["id"]


def test_uma_avaliacao_por_estadia(client, estadia_da_maria, monkeypatch):
    reserva, cabecalho = estadia_da_maria
    congelar_relogio(monkeypatch, fim_da_estadia(CHECK_OUT) + timedelta(days=1))

    assert avaliar(client, reserva["id"], cabecalho).status_code == 201
    assert avaliar(client, reserva["id"], cabecalho).status_code == 409


def test_so_o_hospede_da_reserva_avalia(
    client, estadia_da_maria, criar_usuario, monkeypatch
):
    reserva, _ = estadia_da_maria
    _, cabecalho_outro = criar_usuario("pedro@teste.com", "Pedro")
    congelar_relogio(monkeypatch, fim_da_estadia(CHECK_OUT) + timedelta(days=1))

    # Nem outro hospede nem o administrador avaliam no lugar da Maria.
    assert avaliar(client, reserva["id"], cabecalho_outro).status_code == 404
    assert avaliar(client, reserva["id"]).status_code == 404


def test_reserva_nao_confirmada_nao_pode_ser_avaliada(
    client, cenario, monkeypatch
):
    reserva = reservar(client, cenario)
    cancelar(client, reserva["id"])
    congelar_relogio(monkeypatch, fim_da_estadia(CHECK_OUT) + timedelta(days=1))

    resposta = avaliar(client, reserva["id"])

    assert resposta.status_code == 409
    assert "confirmadas" in resposta.json()["detail"]


def test_nota_fora_da_faixa_returns_422(client, estadia_da_maria):
    reserva, cabecalho = estadia_da_maria
    assert avaliar(client, reserva["id"], cabecalho, nota=6).status_code == 422
    assert avaliar(client, reserva["id"], cabecalho, nota=0).status_code == 422


def test_estadia_sem_avaliacao_returns_404(client, estadia_da_maria):
    reserva, cabecalho = estadia_da_maria
    resposta = client.get(
        f"/api/v1/reservas/{reserva['id']}/avaliacao", headers=cabecalho
    )
    assert resposta.status_code == 404
