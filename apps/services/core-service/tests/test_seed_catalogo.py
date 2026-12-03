"""Frente 2 - seed de demonstracao do catalogo."""

from app.core.seed_catalogo import COMODIDADES, HOTEIS, SERVICOS, TEMPORADAS, semear
from app.models.hotel import Cidade, Comodidade, Hotel
from app.models.reserva import Quarto, ServicoAdicional, Temporada


def contar(db_session):
    return {
        "cidades": db_session.query(Cidade).count(),
        "comodidades": db_session.query(Comodidade).count(),
        "hoteis": db_session.query(Hotel).count(),
        "quartos": db_session.query(Quarto).count(),
        "temporadas": db_session.query(Temporada).count(),
        "servicos": db_session.query(ServicoAdicional).count(),
    }


def test_seed_cria_o_catalogo_de_demonstracao(db_session):
    novos = semear(db_session)

    assert novos == contar(db_session)
    assert novos["hoteis"] == len(HOTEIS)
    assert novos["quartos"] == sum(len(h["quartos"]) for h in HOTEIS)
    assert novos["comodidades"] == len(COMODIDADES)
    assert novos["temporadas"] == len(TEMPORADAS)
    assert novos["servicos"] == len(SERVICOS)


def test_seed_pode_rodar_de_novo_sem_duplicar(db_session):
    semear(db_session)
    antes = contar(db_session)

    novos = semear(db_session)

    assert all(qtd == 0 for qtd in novos.values())
    assert contar(db_session) == antes


def test_seed_nao_mexe_em_hotel_ja_cadastrado(db_session):
    semear(db_session)
    hotel = db_session.query(Hotel).filter(Hotel.estrelas == 5).first()
    hotel.descricao = "Editado pelo admin"
    db_session.commit()

    semear(db_session)

    db_session.refresh(hotel)
    assert hotel.descricao == "Editado pelo admin"


def test_hoteis_do_seed_aparecem_na_api(client, db_session):
    semear(db_session)

    resposta = client.get("/api/v1/hoteis")

    assert resposta.status_code == 200
    assert len(resposta.json()) >= len(HOTEIS)
