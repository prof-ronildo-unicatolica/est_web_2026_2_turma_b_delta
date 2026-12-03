"""Frente 2 - campos de catalogo em Cidade e Hotel."""

import uuid

import pytest
from pydantic import ValidationError

from app.schemas.hotel import CidadeCreateSchema, HotelCreateSchema

POLIGONO = {
    "type": "Polygon",
    "coordinates": [[[-39.0, -4.9], [-38.9, -4.9], [-38.9, -5.0], [-39.0, -4.9]]],
}


# --- Schemas -----------------------------------------------------------------


def test_cidade_normaliza_uf_e_aceita_poligono():
    schema = CidadeCreateSchema(nome="Quixada", uf=" ce", limite_geojson=POLIGONO)

    assert schema.uf == "CE"
    assert schema.limite_geojson["type"] == "Polygon"


@pytest.mark.parametrize("uf", ["C", "CEA", "1E"])
def test_cidade_rejeita_uf_invalida(uf):
    with pytest.raises(ValidationError):
        CidadeCreateSchema(nome="Quixada", uf=uf)


def test_cidade_rejeita_geojson_que_nao_e_poligono():
    with pytest.raises(ValidationError):
        CidadeCreateSchema(
            nome="Quixada", limite_geojson={"type": "Point", "coordinates": [0, 0]}
        )


def test_cidade_rejeita_nome_so_com_espacos():
    with pytest.raises(ValidationError):
        CidadeCreateSchema(nome="   ")


def test_hotel_aplica_trim_no_nome():
    schema = HotelCreateSchema(nome="  Hotel Serra  ", cidade_id=uuid.uuid4())

    assert schema.nome == "Hotel Serra"


def test_hotel_rejeita_nome_so_com_espacos():
    with pytest.raises(ValidationError):
        HotelCreateSchema(nome="   ", cidade_id=uuid.uuid4())


@pytest.mark.parametrize("estrelas", [0, 6, -1])
def test_hotel_rejeita_estrelas_fora_de_1_a_5(estrelas):
    with pytest.raises(ValidationError):
        HotelCreateSchema(nome="Hotel", cidade_id=uuid.uuid4(), estrelas=estrelas)


@pytest.mark.parametrize(
    "campo, valor", [("latitude", 91), ("latitude", -91), ("longitude", 181)]
)
def test_hotel_rejeita_coordenadas_invalidas(campo, valor):
    with pytest.raises(ValidationError):
        HotelCreateSchema(nome="Hotel", cidade_id=uuid.uuid4(), **{campo: valor})


def test_hotel_campos_novos_sao_opcionais():
    schema = HotelCreateSchema(nome="Hotel", cidade_id=uuid.uuid4())

    assert schema.estrelas is None
    assert schema.endereco is None


# --- API ---------------------------------------------------------------------


def test_api_cria_cidade_e_hotel_com_campos_de_catalogo(admin_client):
    cidade = admin_client.post(
        "/api/v1/cidades", json={"nome": "Quixada", "uf": "ce"}
    )
    assert cidade.status_code == 201
    assert cidade.json()["uf"] == "CE"

    resposta = admin_client.post(
        "/api/v1/hoteis",
        json={
            "nome": "  Hotel Pedra da Galinha Choca  ",
            "cidade_id": cidade.json()["id"],
            "estrelas": 4,
            "endereco": "Av. Placido Castelo, 100",
            "latitude": -4.97,
            "longitude": -39.01,
            "descricao": "Vista para os monolitos.",
        },
    )

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["nome"] == "Hotel Pedra da Galinha Choca"
    assert corpo["estrelas"] == 4
    assert corpo["cidade"]["uf"] == "CE"
    assert corpo["comodidades"] == []


def test_api_rejeita_hotel_com_estrelas_invalidas(admin_client):
    cidade = admin_client.post("/api/v1/cidades", json={"nome": "Quixada"})

    resposta = admin_client.post(
        "/api/v1/hoteis",
        json={"nome": "Hotel", "cidade_id": cidade.json()["id"], "estrelas": 7},
    )

    assert resposta.status_code == 422
