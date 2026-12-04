import asyncio
import json
from sqlalchemy.orm import sessionmaker

from app.models.hotel import Cidade, Comodidade, Hotel
from app.models.reserva import Quarto
from app.workers import catalogo_worker


class ColecaoFake:
    def __init__(self):
        self.documentos = {}

    async def replace_one(self, filtro, documento, upsert=False):
        self.documentos[filtro["_id"]] = documento

    async def delete_one(self, filtro):
        self.documentos.pop(filtro["_id"], None)

    async def delete_many(self, filtro):
        ids_validos = filtro["_id"]["$nin"]

        ids_removidos = [
            documento_id
            for documento_id in self.documentos
            if documento_id not in ids_validos
        ]

        for documento_id in ids_removidos:
            self.documentos.pop(documento_id, None)

class MongoFake:
    def __init__(self):
        self.colecao = ColecaoFake()

    def __getitem__(self, nome):
        assert nome == "catalogo_hoteis"
        return self.colecao


class MensagemFake:
    def __init__(self, dados):
        self.body = json.dumps(dados).encode("utf-8")
        self.confirmada = False
        self.rejeitada = False
        self.reenviada = False

    async def ack(self):
        self.confirmada = True

    async def reject(self, requeue=False):
        self.rejeitada = True

    async def nack(self, requeue=False):
        self.reenviada = True


def test_worker_cria_atualiza_e_remove_projecao(db_session, monkeypatch):
    mongo = MongoFake()

    fabrica_sessoes = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(catalogo_worker, "SessionLocal", fabrica_sessoes)
    monkeypatch.setattr(catalogo_worker, "get_mongo_db", lambda: mongo)

    cidade = Cidade(nome="Cidade de Teste", uf="CE")
    comodidade = Comodidade(nome="Wi-Fi de Teste")
    db_session.add_all([cidade, comodidade])
    db_session.flush()

    hotel = Hotel(
        nome="Hotel de Teste",
        cidade_id=cidade.id,
        estrelas=4,
        endereco="Rua de Teste, 100",
        descricao="Hotel fictício para teste",
    )
    hotel.comodidades.append(comodidade)
    db_session.add(hotel)
    db_session.flush()

    quarto = Quarto(
        hotel_id=hotel.id,
        numero="101",
        tipo="standard",
        capacidade=2,
        adultos_inclusos=2,
        preco_diaria=150.00,
    )
    db_session.add(quarto)
    db_session.commit()

    hotel_id = str(hotel.id)
    evento = {"dados": {"hotel_id": hotel_id}}

    # 1. Criação da projeção
    mensagem = MensagemFake(evento)
    asyncio.run(catalogo_worker.atualizar_catalogo(mensagem))

    documento = mongo.colecao.documentos[hotel_id]
    assert documento["nome"] == "Hotel de Teste"
    assert documento["cidade"]["nome"] == "Cidade de Teste"
    assert documento["cidade"]["uf"] == "CE"
    assert documento["comodidades"][0]["nome"] == "Wi-Fi de Teste"
    assert documento["quartos"][0]["numero"] == "101"
    assert documento["quartos"][0]["capacidade"] == 2
    assert documento["quartos"][0]["preco_diaria"] == 150.0
    assert mensagem.confirmada

    # 2. Atualização da projeção
    hotel.nome = "Hotel Atualizado"
    quarto.preco_diaria = 200.00
    db_session.commit()

    mensagem = MensagemFake(evento)
    asyncio.run(catalogo_worker.atualizar_catalogo(mensagem))

    documento = mongo.colecao.documentos[hotel_id]
    assert documento["nome"] == "Hotel Atualizado"
    assert documento["quartos"][0]["preco_diaria"] == 200.0
    assert mensagem.confirmada

    # 3. Remoção da projeção após exclusão do hotel
    db_session.delete(hotel)
    db_session.commit()

    mensagem = MensagemFake(evento)
    asyncio.run(catalogo_worker.atualizar_catalogo(mensagem))

    assert hotel_id not in mongo.colecao.documentos
    assert mensagem.confirmada

def test_reconstruir_catalogo_sincroniza_hoteis(
    db_session, monkeypatch
):
    mongo = MongoFake()

    fabrica_sessoes = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(
        catalogo_worker, "SessionLocal", fabrica_sessoes
    )
    monkeypatch.setattr(
        catalogo_worker, "get_mongo_db", lambda: mongo
    )

    cidade = Cidade(nome="Fortaleza", uf="CE")
    db_session.add(cidade)
    db_session.flush()

    hotel = Hotel(
        nome="Hotel da Reconstrução",
        cidade_id=cidade.id,
        estrelas=4,
        endereco="Rua de Teste",
        descricao="Hotel para teste de reconstrução",
    )
    db_session.add(hotel)
    db_session.commit()

    mongo.colecao.documentos["hotel-antigo"] = {
        "_id": "hotel-antigo"
    }

    asyncio.run(catalogo_worker.reconstruir_catalogo())

    hotel_id = str(hotel.id)

    assert hotel_id in mongo.colecao.documentos
    assert (
        mongo.colecao.documentos[hotel_id]["nome"]
        == "Hotel da Reconstrução"
    )
    assert "hotel-antigo" not in mongo.colecao.documentos

    # Executar novamente deve manter a projeção consistente.
    asyncio.run(catalogo_worker.reconstruir_catalogo())

    assert len(mongo.colecao.documentos) == 1


def test_reconstruir_catalogo_preserva_mongo_se_postgres_vazio(
    db_session, monkeypatch
):
    mongo = MongoFake()

    mongo.colecao.documentos["hotel-existente"] = {
        "_id": "hotel-existente",
        "nome": "Hotel preservado",
    }

    fabrica_sessoes = sessionmaker(bind=db_session.get_bind())
    monkeypatch.setattr(
        catalogo_worker, "SessionLocal", fabrica_sessoes
    )
    monkeypatch.setattr(
        catalogo_worker, "get_mongo_db", lambda: mongo
    )

    asyncio.run(catalogo_worker.reconstruir_catalogo())

    assert "hotel-existente" in mongo.colecao.documentos
    assert (
        mongo.colecao.documentos["hotel-existente"]["nome"]
        == "Hotel preservado"
    )
