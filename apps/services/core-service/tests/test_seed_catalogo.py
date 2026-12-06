"""Frente 2 - seed de demonstracao do catalogo."""

from app.core.seed_catalogo import (
    COMODIDADES,
    FOTOS_DOS_HOTEIS,
    FOTOS_DOS_QUARTOS,
    HOTEIS,
    PASTA_DAS_FOTOS,
    SERVICOS,
    TEMPORADAS,
    semear,
    semear_fotos,
)
from app.models.foto import Foto
from app.models.hotel import Cidade, Comodidade, Hotel
from app.models.reserva import Quarto, ServicoAdicional, Temporada
from app.services.foto_service import FotoService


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


def test_seed_poe_as_fotos_de_demonstracao_uma_vez(db_session, armazenamento_fotos):
    semear(db_session)

    # Duas por hotel (10) e uma por quarto (14).
    assert semear_fotos(db_session, armazenamento_fotos) == 24
    assert semear_fotos(db_session, armazenamento_fotos) == 0

    fotos = db_session.query(Foto).all()
    assert len(fotos) == 24
    # Cada foto guarda a versao reduzida e a miniatura.
    assert len(armazenamento_fotos.arquivos) == 48
    for hotel in db_session.query(Hotel):
        do_hotel = [foto for foto in fotos if foto.hotel_id == hotel.id and foto.quarto_id is None]
        assert sorted(foto.ordem for foto in do_hotel) == [0, 1]
    for quarto in db_session.query(Quarto):
        assert len([foto for foto in fotos if foto.quarto_id == quarto.id]) == 1


def test_seed_nao_mexe_no_album_montado_pelo_administrador(db_session, armazenamento_fotos):
    semear(db_session)
    hotel = db_session.query(Hotel).filter(Hotel.nome == "Hotel Serra do Estevao").one()
    fotos = FotoService(db_session, armazenamento_fotos)
    escolhida = fotos.adicionar_ao_hotel(
        hotel.id, (PASTA_DAS_FOTOS / "quarto-luxo.webp").read_bytes()
    )

    semear_fotos(db_session, armazenamento_fotos)

    assert [foto.id for foto in fotos.listar_do_hotel(hotel.id)] == [escolhida.id]


def test_toda_foto_de_demonstracao_existe_e_tem_credito():
    creditos = (PASTA_DAS_FOTOS / "CREDITOS.md").read_text(encoding="utf-8")
    arquivos = [
        arquivo for lista in FOTOS_DOS_HOTEIS.values() for arquivo in lista
    ] + list(FOTOS_DOS_QUARTOS.values())

    for arquivo in arquivos:
        assert (PASTA_DAS_FOTOS / arquivo).is_file(), arquivo
        assert f"`{arquivo}`" in creditos, arquivo
    # Sem erro de digitacao nos nomes de hotel e nos tipos de quarto.
    assert set(FOTOS_DOS_HOTEIS) <= {dados["nome"] for dados in HOTEIS}
    tipos = {quarto[1] for dados in HOTEIS for quarto in dados["quartos"]}
    assert set(FOTOS_DOS_QUARTOS) <= tipos
