import asyncio
import json
import uuid
from datetime import timedelta

import pytest
from pymongo.errors import DuplicateKeyError, ServerSelectionTimeoutError

from app.core import relogio
from app.workers.audit_worker import (
    EventoInvalidoError,
    montar_documento_historico,
    registrar_historico,
    registrar_log,
)


class ColecaoFalsa:
    """Imita insert_one do Motor, com _id unico como no MongoDB."""

    def __init__(self, falha=None):
        self.documentos = []
        self.falha = falha

    async def insert_one(self, documento):
        if self.falha is not None:
            raise self.falha
        ids = [existente.get("_id") for existente in self.documentos]
        if "_id" in documento and documento["_id"] in ids:
            raise DuplicateKeyError("E11000 duplicate key error")
        self.documentos.append(documento)


class MensagemFalsa:
    def __init__(self, corpo):
        self.body = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        self.desfecho = None

    async def ack(self):
        self.desfecho = "ack"

    async def reject(self, requeue=False):
        self.desfecho = "reject e volta" if requeue else "reject para o descarte"

    async def nack(self, requeue=True):
        self.desfecho = "nack e volta" if requeue else "nack para o descarte"


def evento(nome="RESERVA_SOLICITADA", **campos):
    return {
        "evento_id": str(uuid.uuid4()),
        "evento": nome,
        "reserva_id": str(uuid.uuid4()),
        "status_anterior": None,
        "status_novo": "pendente",
        **campos,
    }


def historico(colecao, mensagem):
    asyncio.run(registrar_historico(colecao, mensagem, espera=0))
    return mensagem.desfecho


@pytest.mark.parametrize(
    "nome",
    ["RESERVA_SOLICITADA", "RESERVA_EM_FILA", "PAGAMENTO_APROVADO", "RESERVA_CANCELADA"],
)
def test_eventos_oficiais_viram_documento_com_o_id_do_evento(nome):
    dados = evento(nome)
    documento = montar_documento_historico(json.dumps(dados).encode())
    assert documento["_id"] == dados["evento_id"]
    assert documento["evento"] == nome
    assert "registrado_em" in documento


def test_evento_e_gravado_e_a_mensagem_confirmada():
    colecao = ColecaoFalsa()
    assert historico(colecao, MensagemFalsa(evento())) == "ack"
    assert len(colecao.documentos) == 1


def test_reentrega_do_mesmo_evento_nao_duplica_o_historico():
    colecao = ColecaoFalsa()
    dados = evento()

    assert historico(colecao, MensagemFalsa(dados)) == "ack"
    assert historico(colecao, MensagemFalsa(dados)) == "ack"
    assert len(colecao.documentos) == 1


@pytest.mark.parametrize(
    "corpo",
    [
        evento("RESERVA_RECUSADA"),
        evento(evento_id=""),
        {"evento": "RESERVA_SOLICITADA"},
        b"nao e json",
        b"[1, 2]",
    ],
    ids=["fora-da-lista-oficial", "sem-evento-id", "sem-ids", "nao-json", "lista"],
)
def test_evento_invalido_vai_para_o_descarte_sem_gravar(corpo):
    colecao = ColecaoFalsa()
    assert historico(colecao, MensagemFalsa(corpo)) == "reject para o descarte"
    assert colecao.documentos == []


def test_evento_invalido_levanta_erro_ao_montar_documento():
    with pytest.raises(EventoInvalidoError):
        montar_documento_historico(json.dumps(evento("OUTRO")).encode())


def test_mongo_fora_do_ar_devolve_a_mensagem_para_a_fila():
    colecao = ColecaoFalsa(falha=ServerSelectionTimeoutError("sem MongoDB"))
    assert historico(colecao, MensagemFalsa(evento())) == "nack e volta"


def test_logs_gerais_continuam_indo_para_logs_auditoria():
    colecao = ColecaoFalsa()
    mensagem = MensagemFalsa({"acao": "CRIAR_DISCIPLINA", "nome": "Web"})

    asyncio.run(registrar_log(colecao, mensagem, espera=0))

    assert mensagem.desfecho == "ack"
    assert colecao.documentos[0]["acao"] == "CRIAR_DISCIPLINA"
    assert "timestamp" in colecao.documentos[0]


def test_log_que_nao_e_objeto_json_e_descartado():
    colecao = ColecaoFalsa()
    mensagem = MensagemFalsa(b"[]")

    asyncio.run(registrar_log(colecao, mensagem, espera=0))

    assert mensagem.desfecho == "reject para o descarte"
    assert colecao.documentos == []


def test_eventos_gerados_pelo_fluxo_real_sao_aceitos(
    client, admin_client, mensageria_falsa, processar_fila
):
    client.headers.update(admin_client.headers)
    cidade = client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()
    hotel = client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Delta", "cidade_id": cidade["id"]}
    ).json()
    quarto = client.post(
        "/api/v1/quartos",
        json={
            "hotel_id": hotel["id"],
            "numero": "101",
            "tipo": "standard",
            "capacidade": 2,
            "preco_diaria": "150.00",
        },
    ).json()
    hospede = client.post(
        "/api/v1/hospedes",
        json={"nome": "Joao Victor", "cpf": "12345678901", "email": "joao@teste.com"},
    ).json()
    check_in = relogio.hoje() + timedelta(days=10)
    reserva = client.post(
        "/api/v1/reservas",
        json={
            "hospede_id": hospede["id"],
            "quarto_id": quarto["id"],
            "check_in": check_in.isoformat(),
            "check_out": (check_in + timedelta(days=2)).isoformat(),
        },
    ).json()
    processar_fila()
    client.patch(f"/api/v1/reservas/{reserva['id']}/cancelar")

    colecao = ColecaoFalsa()
    for mensagem in mensageria_falsa:
        if mensagem["fila"] == "auditoria-reservas":
            assert historico(colecao, MensagemFalsa(mensagem["corpo"])) == "ack"

    assert [documento["evento"] for documento in colecao.documentos] == [
        "RESERVA_SOLICITADA",
        "RESERVA_EM_FILA",
        "PAGAMENTO_APROVADO",
        "RESERVA_CANCELADA",
    ]
