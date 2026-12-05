import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from app.core import relogio
from app.models.reserva import Hospede, Reserva

HOJE = relogio.hoje()


@pytest.fixture
def quarto(admin_client):
    cidade = admin_client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()
    hotel = admin_client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Delta", "cidade_id": cidade["id"]}
    ).json()
    return admin_client.post(
        "/api/v1/quartos",
        json={
            "hotel_id": hotel["id"],
            "numero": "101",
            "tipo": "standard",
            "capacidade": 3,
            "adultos_inclusos": 2,
            "preco_diaria": "100.00",
        },
    ).json()


def criar_temporada(admin_client, nome, inicio, dias, multiplicador, hotel_id=None):
    resposta = admin_client.post(
        "/api/v1/temporadas",
        json={
            "nome": nome,
            "hotel_id": hotel_id,
            "data_inicio": inicio.isoformat(),
            "data_fim": (inicio + timedelta(days=dias - 1)).isoformat(),
            "multiplicador": multiplicador,
        },
    )
    assert resposta.status_code == 201


def gravar_reserva(db_session, quarto_id, check_in, noites, status):
    hospede = db_session.query(Hospede).first()
    if hospede is None:
        hospede = Hospede(nome="Joao", cpf="12345678901", email="joao@teste.com")
        db_session.add(hospede)
        db_session.flush()
    db_session.add(
        Reserva(
            hospede_id=hospede.id,
            quarto_id=uuid.UUID(quarto_id),
            check_in=check_in,
            check_out=check_in + timedelta(days=noites),
            hospedes_quantidade=2,
            status=status,
            valor_total=Decimal("100.00") * noites,
        )
    )
    db_session.commit()


def calendario(client, quarto_id, **params):
    return client.get(f"/api/v1/quartos/{quarto_id}/calendario", params=params)


def test_precos_temporadas_e_noites_ocupadas(
    client, admin_client, db_session, quarto
):
    # Rede x1,5 nos dias 5 e 6; o hotel x2 so no dia 6 (o hotel vence a rede).
    criar_temporada(admin_client, "Rede", HOJE + timedelta(days=5), 2, "1.50")
    criar_temporada(
        admin_client,
        "Festival",
        HOJE + timedelta(days=6),
        1,
        "2.00",
        hotel_id=quarto["hotel"]["id"],
    )
    gravar_reserva(db_session, quarto["id"], HOJE + timedelta(days=10), 2, "confirmada")
    # Pedido ainda na fila pode ser recusado: nao segura o quarto.
    gravar_reserva(db_session, quarto["id"], HOJE + timedelta(days=13), 1, "pendente")

    resposta = calendario(
        client, quarto["id"], inicio=(HOJE - timedelta(days=1)).isoformat(), dias=15
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["adultos_inclusos"] == 2
    dias = {dia["data"]: dia for dia in corpo["dias"]}
    assert len(dias) == 15

    def dia(deslocamento):
        return dias[(HOJE + timedelta(days=deslocamento)).isoformat()]

    assert dia(-1)["disponivel"] is False
    assert dia(-1)["motivo"] == "passado"
    assert dia(-1)["preco"] is None
    assert dia(0)["disponivel"] is True
    assert Decimal(dia(0)["preco"]) == Decimal("100.00")
    assert dia(0)["temporada"] is None
    assert (Decimal(dia(5)["preco"]), dia(5)["temporada"]) == (Decimal("150.00"), "Rede")
    assert (Decimal(dia(6)["preco"]), dia(6)["temporada"]) == (
        Decimal("200.00"),
        "Festival",
    )
    assert [dia(n)["motivo"] for n in (10, 11, 12, 13)] == [
        "ocupado",
        "ocupado",
        None,
        None,
    ]
    # Noite ocupada continua mostrando o preco, so nao pode ser escolhida.
    assert Decimal(dia(10)["preco"]) == Decimal("100.00")


def test_comeca_hoje_e_mostra_31_noites_por_padrao(client, quarto):
    corpo = calendario(client, quarto["id"]).json()

    assert corpo["dias"][0]["data"] == HOJE.isoformat()
    assert len(corpo["dias"]) == 31


def test_alem_de_um_ano_fica_fora_do_periodo(client, quarto):
    inicio = HOJE + timedelta(days=364)

    corpo = calendario(client, quarto["id"], inicio=inicio.isoformat(), dias=3).json()

    assert [dia["motivo"] for dia in corpo["dias"]] == [None, None, "fora_do_periodo"]


@pytest.mark.parametrize("dias", [0, 63])
def test_quantidade_de_dias_fora_do_limite_returns_422(client, quarto, dias):
    assert calendario(client, quarto["id"], dias=dias).status_code == 422


def test_quarto_inexistente_returns_404(client):
    resposta = calendario(client, "00000000-0000-0000-0000-000000000000")
    assert resposta.status_code == 404
