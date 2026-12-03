"""Frente 2 - CRUDs de administracao do catalogo."""

import uuid

import pytest
from pydantic import ValidationError

from app.schemas.catalogo import HotelUpdateSchema

# --- Schemas -----------------------------------------------------------------


def test_edicao_de_hotel_aceita_omitir_mas_nao_anular_nome():
    assert HotelUpdateSchema(estrelas=5).model_dump(exclude_unset=True) == {
        "estrelas": 5
    }
    with pytest.raises(ValidationError):
        HotelUpdateSchema(nome=None)


# --- API ---------------------------------------------------------------------


@pytest.fixture
def hotel(admin_client):
    cidade = admin_client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()
    return admin_client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Serra", "cidade_id": cidade["id"]}
    ).json()


def test_comodidades_cria_lista_rejeita_duplicada_e_remove(admin_client):
    wifi = admin_client.post("/api/v1/comodidades", json={"nome": "Wi-Fi"})
    assert wifi.status_code == 201

    duplicada = admin_client.post("/api/v1/comodidades", json={"nome": "wi-fi"})
    assert duplicada.status_code == 409

    lista = admin_client.get("/api/v1/comodidades").json()
    assert [c["nome"] for c in lista] == ["Wi-Fi"]

    remover = admin_client.delete(f"/api/v1/comodidades/{wifi.json()['id']}")
    assert remover.status_code == 204
    assert admin_client.get("/api/v1/comodidades").json() == []


def test_define_comodidades_do_hotel(admin_client, hotel):
    piscina = admin_client.post("/api/v1/comodidades", json={"nome": "Piscina"})
    wifi = admin_client.post("/api/v1/comodidades", json={"nome": "Wi-Fi"})

    resposta = admin_client.put(
        f"/api/v1/hoteis/{hotel['id']}/comodidades",
        json={"comodidade_ids": [piscina.json()["id"], wifi.json()["id"]]},
    )

    assert resposta.status_code == 200
    nomes = sorted(c["nome"] for c in resposta.json()["comodidades"])
    assert nomes == ["Piscina", "Wi-Fi"]


def test_define_comodidade_inexistente_retorna_404(admin_client, hotel):
    resposta = admin_client.put(
        f"/api/v1/hoteis/{hotel['id']}/comodidades",
        json={"comodidade_ids": [str(uuid.uuid4())]},
    )

    assert resposta.status_code == 404


def test_detalhe_e_edicao_parcial_do_hotel(admin_client, hotel):
    resposta = admin_client.patch(
        f"/api/v1/hoteis/{hotel['id']}", json={"estrelas": 5, "nome": " Hotel Novo "}
    )
    assert resposta.status_code == 200

    detalhe = admin_client.get(f"/api/v1/hoteis/{hotel['id']}").json()
    assert detalhe["estrelas"] == 5
    assert detalhe["nome"] == "Hotel Novo"
    assert detalhe["cidade"]["nome"] == "Quixada"


def test_remove_hotel_sem_reservas(admin_client, hotel):
    assert admin_client.delete(f"/api/v1/hoteis/{hotel['id']}").status_code == 204
    assert admin_client.get(f"/api/v1/hoteis/{hotel['id']}").status_code == 404


def test_rotas_de_escrita_exigem_admin(client, criar_usuario, hotel):
    _, cabecalho = criar_usuario("cliente@teste.com")
    hotel_id = hotel["id"]

    assert client.post("/api/v1/comodidades", json={"nome": "Spa"}).status_code == 401
    assert (
        client.post(
            "/api/v1/comodidades", json={"nome": "Spa"}, headers=cabecalho
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/hoteis/{hotel_id}", json={"estrelas": 1}, headers=cabecalho
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/hoteis/{hotel_id}", headers=cabecalho).status_code
        == 403
    )
