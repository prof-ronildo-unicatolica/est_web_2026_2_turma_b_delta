from datetime import timedelta
from decimal import Decimal

import pytest

from app.core import relogio

INICIO = relogio.hoje() + timedelta(days=20)


@pytest.fixture
def hotel(admin_client):
    cidade = admin_client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()
    return admin_client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Delta", "cidade_id": cidade["id"]}
    ).json()


def temporada(nome="Alta", hotel_id=None, inicio=INICIO, dias=3, multiplicador="1.50"):
    return {
        "nome": nome,
        "hotel_id": hotel_id,
        "data_inicio": inicio.isoformat(),
        "data_fim": (inicio + timedelta(days=dias - 1)).isoformat(),
        "multiplicador": multiplicador,
    }


def test_admin_cria_e_lista_temporadas(admin_client, client, hotel):
    da_rede = admin_client.post("/api/v1/temporadas", json=temporada("Ferias"))
    do_hotel = admin_client.post(
        "/api/v1/temporadas",
        json=temporada("Festival", hotel_id=hotel["id"], multiplicador="2.00"),
    )

    assert da_rede.status_code == do_hotel.status_code == 201
    listadas = client.get("/api/v1/temporadas", params={"hotel_id": hotel["id"]})
    assert {item["nome"] for item in listadas.json()} == {"Ferias", "Festival"}


def test_temporada_exige_administrador(client, criar_usuario, hotel):
    _, cabecalho = criar_usuario("cliente@teste.com")
    assert client.post("/api/v1/temporadas", json=temporada()).status_code == 401
    resposta = client.post("/api/v1/temporadas", json=temporada(), headers=cabecalho)
    assert resposta.status_code == 403


def test_temporadas_sobrepostas_no_mesmo_escopo_returns_409(admin_client, hotel):
    assert admin_client.post("/api/v1/temporadas", json=temporada()).status_code == 201
    sobreposta = temporada("Outra", inicio=INICIO + timedelta(days=2))
    assert admin_client.post("/api/v1/temporadas", json=sobreposta).status_code == 409

    # Escopo diferente (so do hotel) pode coexistir com a temporada da rede.
    do_hotel = {**sobreposta, "hotel_id": hotel["id"]}
    assert admin_client.post("/api/v1/temporadas", json=do_hotel).status_code == 201


@pytest.mark.parametrize(
    "alteracao",
    [
        {"data_fim": (INICIO - timedelta(days=1)).isoformat()},
        {"multiplicador": "0"},
        {"multiplicador": "5.01"},
    ],
    ids=["datas-invertidas", "multiplicador-zero", "multiplicador-acima-de-5"],
)
def test_temporada_invalida_returns_422(admin_client, alteracao):
    resposta = admin_client.post("/api/v1/temporadas", json={**temporada(), **alteracao})
    assert resposta.status_code == 422


def test_temporada_de_hotel_inexistente_returns_404(admin_client):
    payload = temporada(hotel_id="00000000-0000-0000-0000-000000000000")
    assert admin_client.post("/api/v1/temporadas", json=payload).status_code == 404


def test_remover_temporada(admin_client):
    criada = admin_client.post("/api/v1/temporadas", json=temporada()).json()
    assert admin_client.delete(f"/api/v1/temporadas/{criada['id']}").status_code == 204
    assert admin_client.delete(f"/api/v1/temporadas/{criada['id']}").status_code == 404


def test_temporada_do_hotel_vence_a_da_rede_no_preco(admin_client, hotel):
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
    hospede = admin_client.post(
        "/api/v1/hospedes",
        json={"nome": "Joao Victor", "cpf": "12345678901", "email": "joao@teste.com"},
    ).json()
    # Rede x1,5 nas noites 1 e 2; o hotel x2 so na noite 1; a noite 3 e normal.
    admin_client.post("/api/v1/temporadas", json=temporada("Rede", dias=2))
    admin_client.post(
        "/api/v1/temporadas",
        json=temporada("Hotel", hotel_id=hotel["id"], dias=1, multiplicador="2"),
    )

    resposta = admin_client.post(
        "/api/v1/reservas",
        json={
            "hospede_id": hospede["id"],
            "quarto_id": quarto["id"],
            "check_in": INICIO.isoformat(),
            "check_out": (INICIO + timedelta(days=3)).isoformat(),
        },
    )

    assert resposta.status_code == 202
    noites = resposta.json()["detalhamento_preco"]["noites"]
    assert [noite["total"] for noite in noites] == ["300.00", "225.00", "150.00"]
    assert Decimal(resposta.json()["valor_total"]) == Decimal("675.00")


def test_servicos_adicionais(admin_client, client, criar_usuario):
    _, cabecalho = criar_usuario("cliente@teste.com")
    cafe = {"nome": "Cafe da manha", "preco": "30.00", "cobranca": "por_noite"}

    assert client.post("/api/v1/servicos-adicionais", json=cafe, headers=cabecalho).status_code == 403
    criado = admin_client.post("/api/v1/servicos-adicionais", json=cafe)
    assert criado.status_code == 201
    assert admin_client.post("/api/v1/servicos-adicionais", json=cafe).status_code == 409
    invalido = {**cafe, "nome": "Lavanderia", "cobranca": "por_hora"}
    assert admin_client.post("/api/v1/servicos-adicionais", json=invalido).status_code == 422

    assert [s["nome"] for s in client.get("/api/v1/servicos-adicionais").json()] == [
        "Cafe da manha"
    ]
    servico_id = criado.json()["id"]
    assert admin_client.delete(f"/api/v1/servicos-adicionais/{servico_id}").status_code == 204
    assert client.get("/api/v1/servicos-adicionais").json() == []
    rota_admin = "/api/v1/servicos-adicionais/admin"
    assert client.get(rota_admin, headers=cabecalho).status_code == 403
    servicos_admin = admin_client.get(rota_admin).json()
    assert [(item["id"], item["ativo"]) for item in servicos_admin] == [(servico_id, False)]
    assert admin_client.delete(f"/api/v1/servicos-adicionais/{servico_id}").status_code == 404
