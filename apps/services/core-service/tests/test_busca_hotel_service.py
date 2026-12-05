import asyncio
import re
from datetime import date, timedelta
from decimal import Decimal

from app.models.hotel import Cidade, Hotel
from app.models.reserva import Hospede, Quarto, Reserva
from app.services.busca_hotel_service import BuscaHotelService


class CursorFake:
    def __init__(self, documentos):
        self.documentos = documentos

    async def to_list(self, length=None):
        return self.documentos


class ColecaoFake:
    def __init__(self, documentos):
        self.documentos = documentos

    def find(self, filtro):
        cidade_filtro = filtro["cidade.nome"]
        padrao = cidade_filtro["$regex"]
        ignorar_maiusculas = cidade_filtro.get("$options") == "i"

        documentos = [
            documento
            for documento in self.documentos
            if re.search(
                padrao,
                documento["cidade"]["nome"],
                re.IGNORECASE if ignorar_maiusculas else 0,
            )
            and (
                "estrelas" not in filtro
                or documento.get("estrelas") == filtro["estrelas"]
            )
        ]

        return CursorFake(documentos)


class MongoFake:
    def __init__(self, documentos):
        self.colecao = ColecaoFake(documentos)

    def __getitem__(self, nome):
        assert nome == "catalogo_hoteis"
        return self.colecao


def criar_hotel(db_session, nome, cidade_nome="Fortaleza", estrelas=4):
    cidade = (
        db_session.query(Cidade)
        .filter(Cidade.nome == cidade_nome)
        .first()
    )

    if cidade is None:
        cidade = Cidade(nome=cidade_nome, uf="CE")
        db_session.add(cidade)
        db_session.flush()

    hotel = Hotel(
        nome=nome,
        cidade_id=cidade.id,
        estrelas=estrelas,
        endereco="Rua de Teste, 100",
        descricao="Hotel para testes",
    )
    db_session.add(hotel)
    db_session.flush()

    return hotel


def criar_quarto(db_session, hotel, numero, capacidade=2):
    quarto = Quarto(
        hotel_id=hotel.id,
        numero=numero,
        tipo="standard",
        capacidade=capacidade,
        adultos_inclusos=capacidade,
        preco_diaria=Decimal("150.00"),
    )
    db_session.add(quarto)
    db_session.flush()
    return quarto


def documento_hotel(hotel, cidade_nome="Fortaleza", estrelas=4):
    return {
        "_id": str(hotel.id),
        "nome": hotel.nome,
        "cidade": {"nome": cidade_nome, "uf": "CE"},
        "estrelas": estrelas,
        "endereco": hotel.endereco,
        "descricao": hotel.descricao,
        "comodidades": [],
    }


def configurar_mongo(monkeypatch, documentos):
    from app.services import busca_hotel_service

    mongo = MongoFake(documentos)
    monkeypatch.setattr(
        busca_hotel_service,
        "get_mongo_db",
        lambda: mongo,
    )


def test_busca_aplica_filtros_de_cidade_estrelas_e_capacidade(
    db_session, monkeypatch
):
    hotel_correto = criar_hotel(db_session, "Hotel Correto", estrelas=4)
    hotel_outra_categoria = criar_hotel(
        db_session, "Hotel Três Estrelas", cidade_nome="Fortaleza", estrelas=3
    )
    hotel_outra_cidade = criar_hotel(
        db_session, "Hotel de Outra Cidade", cidade_nome="Sobral", estrelas=4
    )

    quarto_compativel = criar_quarto(
        db_session, hotel_correto, "101", capacidade=3
    )
    criar_quarto(db_session, hotel_correto, "102", capacidade=1)
    sem_criancas = criar_quarto(db_session, hotel_correto, "103", capacidade=4)
    sem_criancas.max_criancas = 0
    db_session.flush()

    documentos = [
        documento_hotel(hotel_correto),
        documento_hotel(hotel_outra_categoria, estrelas=3),
        documento_hotel(hotel_outra_cidade, cidade_nome="Sobral"),
    ]
    configurar_mongo(monkeypatch, documentos)

    resultados = asyncio.run(
        BuscaHotelService(db_session).buscar(
            cidade=" fortaleza ",
            check_in=date.today() + timedelta(days=10),
            check_out=date.today() + timedelta(days=12),
            adultos=2,
            criancas=1,
            estrelas=4,
        )
    )

    assert len(resultados) == 1
    assert resultados[0]["nome"] == "Hotel Correto"
    assert resultados[0]["media_avaliacoes"] is None
    assert len(resultados[0]["quartos"]) == 1
    assert resultados[0]["quartos"][0]["id"] == str(quarto_compativel.id)


def test_busca_exclui_quartos_em_processamento_e_confirmados(
    db_session, monkeypatch
):
    # Mesma regra de /quartos/disponiveis: so segura o quarto a reserva que o
    # worker ja pegou (processando) ou confirmou. Pendente ainda pode ser recusada.
    hotel = criar_hotel(db_session, "Hotel de Disponibilidade")

    quarto_pendente = criar_quarto(db_session, hotel, "101")
    quarto_confirmado = criar_quarto(db_session, hotel, "102")
    quarto_cancelado = criar_quarto(db_session, hotel, "103")
    quarto_processando = criar_quarto(db_session, hotel, "104")

    hospede = Hospede(
        nome="Hóspede de Teste",
        cpf="12345678901",
        email="hospede.teste@example.com",
    )
    db_session.add(hospede)
    db_session.flush()

    check_in = date.today() + timedelta(days=10)
    check_out = check_in + timedelta(days=2)

    db_session.add_all([
        Reserva(
            hospede_id=hospede.id,
            quarto_id=quarto_pendente.id,
            check_in=check_in,
            check_out=check_out,
            hospedes_quantidade=2,
            status="pendente",
            valor_total=Decimal("300.00"),
        ),
        Reserva(
            hospede_id=hospede.id,
            quarto_id=quarto_confirmado.id,
            check_in=check_in,
            check_out=check_out,
            hospedes_quantidade=2,
            status="confirmada",
            valor_total=Decimal("300.00"),
        ),
        Reserva(
            hospede_id=hospede.id,
            quarto_id=quarto_cancelado.id,
            check_in=check_in,
            check_out=check_out,
            hospedes_quantidade=2,
            status="cancelada",
            valor_total=Decimal("300.00"),
        ),
        Reserva(
            hospede_id=hospede.id,
            quarto_id=quarto_processando.id,
            check_in=check_in,
            check_out=check_out,
            hospedes_quantidade=2,
            status="processando",
            valor_total=Decimal("300.00"),
        ),
    ])
    db_session.commit()

    configurar_mongo(monkeypatch, [documento_hotel(hotel)])

    resultados = asyncio.run(
        BuscaHotelService(db_session).buscar(
            cidade="Fortaleza",
            check_in=check_in,
            check_out=check_out,
            adultos=2,
            criancas=0,
        )
    )

    assert len(resultados) == 1
    ids_disponiveis = {
        quarto["id"] for quarto in resultados[0]["quartos"]
    }

    assert str(quarto_confirmado.id) not in ids_disponiveis
    assert str(quarto_processando.id) not in ids_disponiveis
    assert str(quarto_pendente.id) in ids_disponiveis
    assert str(quarto_cancelado.id) in ids_disponiveis

    com_ocupados = asyncio.run(
        BuscaHotelService(db_session).buscar(
            cidade="Fortaleza",
            check_in=check_in,
            check_out=check_out,
            adultos=2,
            criancas=0,
            incluir_ocupados=True,
        )
    )
    assert {quarto["id"]: quarto["disponivel"] for quarto in com_ocupados[0]["quartos"]} == {
        str(quarto_pendente.id): True,
        str(quarto_confirmado.id): False,
        str(quarto_cancelado.id): True,
        str(quarto_processando.id): False,
    }


def test_busca_retorna_lista_vazia_quando_nao_encontra_hoteis(
    db_session, monkeypatch
):
    configurar_mongo(monkeypatch, [])

    resultados = asyncio.run(
        BuscaHotelService(db_session).buscar(
            cidade="Fortaleza",
            check_in=date.today() + timedelta(days=10),
            check_out=date.today() + timedelta(days=12),
            adultos=1,
            criancas=0,
        )
    )

    assert resultados == []
