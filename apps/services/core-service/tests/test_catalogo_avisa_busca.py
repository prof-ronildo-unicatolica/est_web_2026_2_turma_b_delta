"""Integracao das Frentes 2 e 3: o catalogo avisa a busca pelo outbox.

Cada mudanca que aparece na busca grava um OutboxEvento; o outbox-publisher
publica e o catalogo-worker recarrega (ou remove) o hotel no MongoDB.
"""

from datetime import timedelta

import pytest

from app.core import relogio
from app.core.seed_catalogo import HOTEIS, semear
from app.models.outbox import OutboxEvento
from app.services import busca_hotel_service


@pytest.fixture
def avisos_novos(db_session):
    """Devolve os hoteis avisados desde a chamada anterior."""
    vistos = set()

    def novos() -> list[str]:
        recentes = [
            evento
            for evento in db_session.query(OutboxEvento).all()
            if evento.id not in vistos
        ]
        vistos.update(evento.id for evento in recentes)
        assert all(e.tipo_evento == "catalogo.hotel.atualizar" for e in recentes)
        return sorted(str(evento.agregado_id) for evento in recentes)

    return novos


@pytest.fixture
def cidade(admin_client):
    return admin_client.post(
        "/api/v1/cidades", json={"nome": "Quixada", "uf": "CE"}
    ).json()


@pytest.fixture
def hotel(admin_client, cidade):
    return admin_client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Serra", "cidade_id": cidade["id"]}
    ).json()


def test_desativar_hotel_avisa_a_busca(admin_client, hotel, avisos_novos):
    avisos_novos()

    resposta = admin_client.patch(f"/api/v1/hoteis/{hotel['id']}", json={"ativo": False})

    assert resposta.status_code == 200
    assert resposta.json()["ativo"] is False
    assert avisos_novos() == [hotel["id"]]


def test_ativo_nao_pode_ser_nulo(admin_client, hotel):
    resposta = admin_client.patch(f"/api/v1/hoteis/{hotel['id']}", json={"ativo": None})
    assert resposta.status_code == 422


def test_renomear_cidade_avisa_todos_os_hoteis_dela(
    admin_client, cidade, hotel, avisos_novos
):
    outro = admin_client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Centro", "cidade_id": cidade["id"]}
    ).json()
    avisos_novos()

    resposta = admin_client.patch(
        f"/api/v1/cidades/{cidade['id']}", json={"nome": "Quixada Nova"}
    )

    assert resposta.status_code == 200
    assert avisos_novos() == sorted([hotel["id"], outro["id"]])


def test_quarto_comodidades_e_remocoes_avisam_a_busca(
    admin_client, hotel, avisos_novos
):
    avisos_novos()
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
    piscina = admin_client.post("/api/v1/comodidades", json={"nome": "Piscina"}).json()
    assert avisos_novos() == [hotel["id"]]

    operacoes = [
        (
            "PUT",
            f"/api/v1/hoteis/{hotel['id']}/comodidades",
            {"comodidade_ids": [piscina["id"]]},
        ),
        ("PATCH", f"/api/v1/quartos/{quarto['id']}", {"preco_diaria": "180.00"}),
        ("DELETE", f"/api/v1/comodidades/{piscina['id']}", None),
        ("DELETE", f"/api/v1/quartos/{quarto['id']}", None),
        ("DELETE", f"/api/v1/hoteis/{hotel['id']}", None),
    ]
    for metodo, rota, corpo in operacoes:
        resposta = admin_client.request(metodo, rota, json=corpo)
        assert resposta.status_code < 300, (rota, resposta.text)
        assert avisos_novos() == [hotel["id"]], rota


def test_seed_avisa_a_busca_uma_vez_por_hotel(db_session, avisos_novos):
    semear(db_session)
    assert len(avisos_novos()) == len(HOTEIS)

    semear(db_session)
    assert avisos_novos() == []


class ColecaoVazia:
    def find(self, filtro):
        return self

    async def to_list(self, length=None):
        return []


def test_rota_de_busca_nao_e_confundida_com_detalhe_do_hotel(client, monkeypatch):
    # /hoteis/busca precisa vir antes de /hoteis/{hotel_id} (catalogo.py).
    monkeypatch.setattr(
        busca_hotel_service,
        "get_mongo_db",
        lambda: {"catalogo_hoteis": ColecaoVazia()},
    )
    check_in = relogio.hoje() + timedelta(days=10)
    parametros = {
        "cidade": "Quixada",
        "check_in": check_in.isoformat(),
        "check_out": (check_in + timedelta(days=2)).isoformat(),
    }

    resposta = client.get("/api/v1/hoteis/busca", params=parametros)

    assert resposta.status_code == 200
    assert resposta.json() == []
    no_passado = {
        **parametros,
        "check_in": (relogio.hoje() - timedelta(days=1)).isoformat(),
    }
    assert client.get("/api/v1/hoteis/busca", params=no_passado).status_code == 422
