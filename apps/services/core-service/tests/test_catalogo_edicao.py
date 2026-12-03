"""Frente 2 - edicao e remocao de cidades, quartos, temporadas e servicos."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.reserva import Hospede, Reserva, StatusReserva
from app.schemas.catalogo import (
    CidadeUpdateSchema,
    QuartoUpdateSchema,
    TemporadaUpdateSchema,
)

# --- Schemas -----------------------------------------------------------------


def test_edicao_de_cidade_normaliza_uf_e_rejeita_invalida():
    assert CidadeUpdateSchema(uf=" ce").uf == "CE"
    with pytest.raises(ValidationError):
        CidadeUpdateSchema(uf="C1")


def test_edicao_rejeita_nulo_em_campo_obrigatorio():
    with pytest.raises(ValidationError):
        QuartoUpdateSchema(capacidade=None)
    with pytest.raises(ValidationError):
        TemporadaUpdateSchema(multiplicador=None)


# --- Fixtures ----------------------------------------------------------------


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


@pytest.fixture
def quarto(admin_client, hotel):
    resposta = admin_client.post(
        "/api/v1/quartos",
        json={
            "hotel_id": hotel["id"],
            "numero": "101",
            "tipo": "standard",
            "capacidade": 3,
            "preco_diaria": "200.00",
        },
    )
    assert resposta.status_code == 201
    return resposta.json()


def reservar(db_session, quarto_id, status=StatusReserva.CONFIRMADA, hospedes=3):
    hospede = Hospede(
        nome="Hospede Teste",
        cpf=str(uuid.uuid4().int)[:11],
        email=f"{uuid.uuid4().hex[:8]}@teste.com",
    )
    db_session.add(hospede)
    db_session.flush()
    hoje = date.today()
    db_session.add(
        Reserva(
            hospede_id=hospede.id,
            quarto_id=uuid.UUID(quarto_id),
            check_in=hoje + timedelta(days=10),
            check_out=hoje + timedelta(days=12),
            adultos=hospedes,
            hospedes_quantidade=hospedes,
            status=status,
            valor_total=Decimal("400.00"),
        )
    )
    db_session.commit()


# --- Cidades -----------------------------------------------------------------


def test_edita_cidade(admin_client, cidade):
    resposta = admin_client.patch(
        f"/api/v1/cidades/{cidade['id']}", json={"nome": " Quixada CE ", "uf": "ce"}
    )

    assert resposta.status_code == 200
    assert resposta.json()["nome"] == "Quixada CE"
    assert resposta.json()["uf"] == "CE"


def test_edicao_de_cidade_rejeita_nome_repetido(admin_client, cidade):
    admin_client.post("/api/v1/cidades", json={"nome": "Fortaleza"})

    resposta = admin_client.patch(
        f"/api/v1/cidades/{cidade['id']}", json={"nome": "fortaleza"}
    )

    assert resposta.status_code == 409


def test_nao_remove_cidade_com_hotel(admin_client, cidade, hotel):
    resposta = admin_client.delete(f"/api/v1/cidades/{cidade['id']}")

    assert resposta.status_code == 409


def test_remove_cidade_sem_hotel(admin_client, cidade):
    assert admin_client.delete(f"/api/v1/cidades/{cidade['id']}").status_code == 204
    assert admin_client.get("/api/v1/cidades").json() == []


def test_cidade_inexistente_retorna_404(admin_client):
    resposta = admin_client.patch(f"/api/v1/cidades/{uuid.uuid4()}", json={"uf": "CE"})

    assert resposta.status_code == 404


# --- Quartos -----------------------------------------------------------------


def test_edita_quarto(admin_client, quarto):
    resposta = admin_client.patch(
        f"/api/v1/quartos/{quarto['id']}",
        json={"preco_diaria": "250.00", "adultos_inclusos": 2},
    )

    assert resposta.status_code == 200
    assert Decimal(resposta.json()["preco_diaria"]) == Decimal("250.00")
    assert resposta.json()["adultos_inclusos"] == 2


def test_edicao_de_quarto_rejeita_inclusos_acima_da_capacidade(admin_client, quarto):
    resposta = admin_client.patch(
        f"/api/v1/quartos/{quarto['id']}", json={"adultos_inclusos": 4}
    )

    assert resposta.status_code == 422


def test_edicao_de_quarto_rejeita_numero_repetido_no_hotel(admin_client, hotel, quarto):
    admin_client.post(
        "/api/v1/quartos",
        json={
            "hotel_id": hotel["id"],
            "numero": "102",
            "tipo": "standard",
            "capacidade": 2,
            "preco_diaria": "180.00",
        },
    )

    resposta = admin_client.patch(
        f"/api/v1/quartos/{quarto['id']}", json={"numero": "102"}
    )

    assert resposta.status_code == 409


def test_nao_reduz_capacidade_abaixo_de_reserva_ativa(admin_client, db_session, quarto):
    reservar(db_session, quarto["id"], hospedes=3)

    resposta = admin_client.patch(
        f"/api/v1/quartos/{quarto['id']}",
        json={"capacidade": 2, "adultos_inclusos": 2},
    )

    assert resposta.status_code == 409


def test_remove_quarto_sem_reserva(admin_client, quarto):
    assert admin_client.delete(f"/api/v1/quartos/{quarto['id']}").status_code == 204


def test_nao_remove_quarto_nem_hotel_com_historico_de_reserva(
    admin_client, db_session, hotel, quarto
):
    reservar(db_session, quarto["id"], status=StatusReserva.CONCLUIDA)

    assert admin_client.delete(f"/api/v1/quartos/{quarto['id']}").status_code == 409
    assert admin_client.delete(f"/api/v1/hoteis/{hotel['id']}").status_code == 409


# --- Temporadas e servicos ---------------------------------------------------


def criar_temporada(admin_client, nome, inicio, fim, hotel_id=None):
    return admin_client.post(
        "/api/v1/temporadas",
        json={
            "nome": nome,
            "data_inicio": inicio,
            "data_fim": fim,
            "multiplicador": "1.50",
            "hotel_id": hotel_id,
        },
    )


def test_edita_temporada(admin_client):
    temporada = criar_temporada(
        admin_client, "Alta temporada", "2027-01-01", "2027-01-31"
    ).json()

    resposta = admin_client.patch(
        f"/api/v1/temporadas/{temporada['id']}",
        json={"multiplicador": "1.75", "data_fim": "2027-02-02"},
    )

    assert resposta.status_code == 200
    assert Decimal(resposta.json()["multiplicador"]) == Decimal("1.75")


def test_edicao_de_temporada_rejeita_sobreposicao_e_periodo_invertido(admin_client):
    janeiro = criar_temporada(
        admin_client, "Janeiro", "2027-01-01", "2027-01-31"
    ).json()
    criar_temporada(admin_client, "Carnaval", "2027-02-05", "2027-02-10")

    sobreposta = admin_client.patch(
        f"/api/v1/temporadas/{janeiro['id']}", json={"data_fim": "2027-02-06"}
    )
    invertida = admin_client.patch(
        f"/api/v1/temporadas/{janeiro['id']}", json={"data_inicio": "2027-03-01"}
    )

    assert sobreposta.status_code == 409
    assert invertida.status_code == 422


def test_edita_e_reativa_servico(admin_client):
    servico = admin_client.post(
        "/api/v1/servicos-adicionais",
        json={"nome": "Cafe da manha", "preco": "35.00", "cobranca": "por_noite"},
    ).json()
    admin_client.delete(f"/api/v1/servicos-adicionais/{servico['id']}")
    assert admin_client.get("/api/v1/servicos-adicionais").json() == []

    resposta = admin_client.patch(
        f"/api/v1/servicos-adicionais/{servico['id']}",
        json={"preco": "40.00", "ativo": True},
    )

    assert resposta.status_code == 200
    assert Decimal(resposta.json()["preco"]) == Decimal("40.00")
    assert len(admin_client.get("/api/v1/servicos-adicionais").json()) == 1


# --- Permissoes --------------------------------------------------------------


def test_edicao_e_remocao_exigem_admin(client, criar_usuario, cidade, quarto):
    _, cabecalho = criar_usuario("cliente@teste.com")

    chamadas = [
        ("patch", f"/api/v1/cidades/{cidade['id']}", {"uf": "PE"}),
        ("delete", f"/api/v1/cidades/{cidade['id']}", None),
        ("patch", f"/api/v1/quartos/{quarto['id']}", {"tipo": "luxo"}),
        ("delete", f"/api/v1/quartos/{quarto['id']}", None),
        ("patch", f"/api/v1/temporadas/{uuid.uuid4()}", {"nome": "Teste"}),
        ("patch", f"/api/v1/servicos-adicionais/{uuid.uuid4()}", {"preco": "1"}),
    ]
    for metodo, url, corpo in chamadas:
        kwargs = {"json": corpo} if corpo is not None else {}
        assert getattr(client, metodo)(url, **kwargs).status_code == 401
        assert (
            getattr(client, metodo)(url, headers=cabecalho, **kwargs).status_code == 403
        )
