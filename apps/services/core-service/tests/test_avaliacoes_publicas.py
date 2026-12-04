import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from app.core import relogio
from app.models.reserva import Avaliacao, Hospede, Reserva, agora_utc
from app.services.avaliacao_publica_service import nome_publico


@pytest.fixture
def hotel_com_quarto(admin_client):
    cidade = admin_client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()

    def criar(nome_hotel):
        hotel = admin_client.post(
            "/api/v1/hoteis", json={"nome": nome_hotel, "cidade_id": cidade["id"]}
        ).json()
        quarto = admin_client.post(
            "/api/v1/quartos",
            json={
                "hotel_id": hotel["id"],
                "numero": "101",
                "tipo": "standard",
                "capacidade": 2,
                "preco_diaria": "150.00",
            },
        ).json()
        return hotel, quarto

    return criar


def avaliar_estadia(db_session, quarto_id, nome, cpf, nota, comentario, dias_atras):
    """Estadia ja concluida e avaliada, gravada direto no banco."""
    hospede = Hospede(nome=nome, cpf=cpf, email=f"{cpf}@teste.com")
    db_session.add(hospede)
    db_session.flush()
    check_out = relogio.hoje() - timedelta(days=dias_atras)
    reserva = Reserva(
        hospede_id=hospede.id,
        quarto_id=uuid.UUID(quarto_id),
        check_in=check_out - timedelta(days=2),
        check_out=check_out,
        hospedes_quantidade=1,
        status="concluida",
        valor_total=Decimal("300.00"),
    )
    db_session.add(reserva)
    db_session.flush()
    db_session.add(
        Avaliacao(
            reserva_id=reserva.id,
            hospede_id=hospede.id,
            nota=nota,
            comentario=comentario,
            criada_em=agora_utc() - timedelta(days=dias_atras),
        )
    )
    db_session.commit()


def test_hotel_sem_avaliacoes(client, hotel_com_quarto):
    hotel, _ = hotel_com_quarto("Hotel Novo")

    resposta = client.get(f"/api/v1/hoteis/{hotel['id']}/avaliacoes")

    assert resposta.status_code == 200
    assert resposta.json() == {
        "hotel_id": hotel["id"],
        "media": None,
        "total": 0,
        "avaliacoes": [],
    }


def test_lista_as_mais_recentes_primeiro_com_nome_abreviado(
    client, db_session, hotel_com_quarto
):
    hotel, quarto = hotel_com_quarto("Hotel Serra")
    outro_hotel, outro_quarto = hotel_com_quarto("Hotel Praia")
    avaliar_estadia(
        db_session, quarto["id"], "Pedro", "11111111111", 3, None, dias_atras=10
    )
    avaliar_estadia(
        db_session,
        quarto["id"],
        "Maria da Silva",
        "22222222222",
        5,
        "Vista linda e cafe otimo.",
        dias_atras=1,
    )
    avaliar_estadia(
        db_session, outro_quarto["id"], "Ana Lima", "33333333333", 1, "Nao", 2
    )

    corpo = client.get(f"/api/v1/hoteis/{hotel['id']}/avaliacoes").json()

    assert corpo["media"] == 4.0
    assert corpo["total"] == 2
    assert [(a["autor"], a["nota"]) for a in corpo["avaliacoes"]] == [
        ("Maria S.", 5),
        ("Pedro", 3),
    ]
    assert corpo["avaliacoes"][0]["comentario"] == "Vista linda e cafe otimo."
    # O limite corta a lista, mas a media e o total continuam do hotel inteiro.
    limitada = client.get(
        f"/api/v1/hoteis/{hotel['id']}/avaliacoes", params={"limite": 1}
    ).json()
    assert len(limitada["avaliacoes"]) == 1
    assert limitada["total"] == 2
    assert client.get(f"/api/v1/hoteis/{outro_hotel['id']}/avaliacoes").json()[
        "total"
    ] == 1


def test_hotel_inexistente_returns_404(client):
    resposta = client.get(
        "/api/v1/hoteis/00000000-0000-0000-0000-000000000000/avaliacoes"
    )
    assert resposta.status_code == 404


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("Maria da Silva", "Maria S."),
        ("  Joao   victor  ", "Joao V."),
        ("Pedro", "Pedro"),
        ("   ", "Hospede"),
    ],
)
def test_nome_publico(nome, esperado):
    assert nome_publico(nome) == esperado
