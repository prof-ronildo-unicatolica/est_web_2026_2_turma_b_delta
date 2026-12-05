import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core import rabbitmq, relogio
from app.core.database import get_mongo_db
from app.main import app
from app.repositories.outbox_repository import OutboxRepository
from app.services import outbox_service
from app.services.pagamento import GatewayPagamentoSimulado

HOJE = relogio.hoje()
CHECK_IN = HOJE + timedelta(days=10)
CHECK_OUT = CHECK_IN + timedelta(days=3)


@pytest.fixture(autouse=True)
def authenticate_reservation_tests(client, admin_client):
    client.headers.update(admin_client.headers)


def criar_hotel(client):
    cidade = client.post("/api/v1/cidades", json={"nome": "Quixada"}).json()
    return client.post(
        "/api/v1/hoteis", json={"nome": "Hotel Delta", "cidade_id": cidade["id"]}
    ).json()


def criar_quarto(
    client, hotel_id, numero="101", capacidade=2, preco="150.00", **tarifa
):
    return client.post(
        "/api/v1/quartos",
        json={
            "hotel_id": hotel_id,
            "numero": numero,
            "tipo": "standard",
            "capacidade": capacidade,
            "preco_diaria": preco,
            **tarifa,
        },
    )


def criar_hospede(client, cpf="12345678901", email="joao@teste.com", headers=None):
    return client.post(
        "/api/v1/hospedes",
        json={
            "nome": "Joao Victor",
            "cpf": cpf,
            "email": email,
            "telefone": "88999998888",
        },
        headers=headers,
    )


@pytest.fixture
def cenario(client):
    hotel = criar_hotel(client)
    quarto = criar_quarto(
        client,
        hotel["id"],
        capacidade=4,
        adultos_inclusos=2,
        valor_adulto_extra="60.00",
    ).json()
    hospede = criar_hospede(client).json()
    return {"hotel": hotel, "quarto": quarto, "hospede": hospede}


def dados_reserva(cenario, **campos):
    return {
        "hospede_id": cenario["hospede"]["id"],
        "quarto_id": cenario["quarto"]["id"],
        "check_in": CHECK_IN.isoformat(),
        "check_out": CHECK_OUT.isoformat(),
        **campos,
    }


def pedir(client, cenario, headers=None, **campos):
    return client.post(
        "/api/v1/reservas", json=dados_reserva(cenario, **campos), headers=headers
    )


def status_de(client, reserva_id, headers=None):
    return client.get(f"/api/v1/reservas/{reserva_id}/status", headers=headers).json()


def test_criar_hospede_returns_201(client):
    resposta = criar_hospede(client)
    assert resposta.status_code == 201
    assert resposta.json()["cpf"] == "12345678901"


def test_criar_hospede_com_cpf_duplicado_returns_409(client):
    criar_hospede(client)
    resposta = criar_hospede(client)
    assert resposta.status_code == 409


def test_criar_hospede_com_cpf_invalido_returns_422(client):
    resposta = client.post(
        "/api/v1/hospedes",
        json={"nome": "Teste", "cpf": "123", "email": "a@b.com"},
    )
    assert resposta.status_code == 422


def test_criar_quarto_returns_201(client):
    hotel = criar_hotel(client)
    resposta = criar_quarto(client, hotel["id"])
    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["hotel"]["nome"] == "Hotel Delta"
    # Sem configuracao, a diaria cobre todos os adultos que cabem no quarto.
    assert corpo["adultos_inclusos"] == 2
    assert Decimal(corpo["valor_adulto_extra"]) == 0


def test_criar_quarto_com_tarifa_de_adulto_extra(client):
    hotel = criar_hotel(client)
    resposta = criar_quarto(
        client, hotel["id"], capacidade=4, adultos_inclusos=2, valor_adulto_extra="60"
    )
    assert resposta.status_code == 201
    assert resposta.json()["adultos_inclusos"] == 2
    assert Decimal(resposta.json()["valor_adulto_extra"]) == Decimal("60.00")


def test_adultos_inclusos_acima_da_capacidade_returns_422(client):
    hotel = criar_hotel(client)
    resposta = criar_quarto(client, hotel["id"], capacidade=2, adultos_inclusos=3)
    assert resposta.status_code == 422


def test_criar_quarto_com_numero_duplicado_returns_409(client):
    hotel = criar_hotel(client)
    criar_quarto(client, hotel["id"])
    resposta = criar_quarto(client, hotel["id"])
    assert resposta.status_code == 409


def test_criar_quarto_em_hotel_inexistente_returns_404(client):
    resposta = criar_quarto(client, "00000000-0000-0000-0000-000000000000")
    assert resposta.status_code == 404


def test_solicitar_reserva_returns_202_e_publica_na_fila(
    client, cenario, mensageria_falsa
):
    resposta = pedir(client, cenario, adultos=2)

    assert resposta.status_code == 202
    corpo = resposta.json()
    assert corpo["status"] == "pendente"
    assert resposta.headers["location"] == f"/api/v1/reservas/{corpo['id']}/status"
    assert Decimal(corpo["valor_total"]) == Decimal("450.00")
    solicitacoes = [
        m for m in mensageria_falsa if m["fila"] == "solicitacoes-reserva"
    ]
    assert [m["corpo"] for m in solicitacoes] == [{"reserva_id": corpo["id"]}]
    assert solicitacoes[0]["message_id"]

    status = status_de(client, corpo["id"])
    assert status["status"] == "em_fila"
    assert [h["evento"] for h in status["historico"]] == [
        "RESERVA_SOLICITADA",
        "RESERVA_EM_FILA",
    ]


def test_valor_enviado_pelo_cliente_e_rejeitado(client, cenario):
    resposta = pedir(client, cenario, valor_total="1.00")
    assert resposta.status_code == 422


def test_exemplo_completo_de_preco_pela_api(client, cenario):
    quarto = criar_quarto(
        client,
        cenario["hotel"]["id"],
        numero="501",
        capacidade=5,
        adultos_inclusos=2,
        valor_adulto_extra="60.00",
    ).json()
    temporada = client.post(
        "/api/v1/temporadas",
        json={
            "nome": "Alta temporada",
            "hotel_id": cenario["hotel"]["id"],
            "data_inicio": CHECK_IN.isoformat(),
            "data_fim": (CHECK_IN + timedelta(days=1)).isoformat(),
            "multiplicador": "1.50",
        },
    )
    assert temporada.status_code == 201

    resposta = client.post(
        "/api/v1/reservas",
        json={
            "hospede_id": cenario["hospede"]["id"],
            "quarto_id": quarto["id"],
            "check_in": CHECK_IN.isoformat(),
            "check_out": (CHECK_IN + timedelta(days=2)).isoformat(),
            "adultos": 3,
            "criancas": 1,
            "bebes": 1,
            "berco": True,
            "early_checkin": True,
            "tipo_tarifa": "nao_reembolsavel",
        },
    )

    assert resposta.status_code == 202
    corpo = resposta.json()
    assert Decimal(corpo["valor_total"]) == Decimal("708.75")
    assert corpo["detalhamento_preco"]["desconto_nao_reembolsavel"] == "78.75"
    assert corpo["hospedes_quantidade"] == 5
    assert (corpo["adultos"], corpo["criancas"], corpo["bebes"]) == (3, 1, 1)
    assert corpo["berco"] is True


def test_capacidade_conta_adultos_criancas_e_bebes(client, cenario):
    resposta = pedir(client, cenario, adultos=2, criancas=1, bebes=2)
    assert resposta.status_code == 409
    assert "comporta ate 4" in resposta.json()["detail"]


def test_berco_sem_bebe_returns_422(client, cenario):
    assert pedir(client, cenario, berco=True).status_code == 422


def test_servico_repetido_no_pedido_returns_422(client, cenario):
    servico_id = "00000000-0000-0000-0000-000000000001"
    resposta = pedir(
        client,
        cenario,
        servicos=[{"servico_id": servico_id}, {"servico_id": servico_id}],
    )
    assert resposta.status_code == 422


@pytest.mark.parametrize(
    ("check_in", "check_out"),
    [
        (CHECK_OUT, CHECK_IN),
        (HOJE - timedelta(days=2), HOJE + timedelta(days=1)),
        (CHECK_IN, CHECK_IN + timedelta(days=31)),
        (HOJE + timedelta(days=400), HOJE + timedelta(days=402)),
    ],
    ids=["check-out-antes", "check-in-no-passado", "mais-de-30-diarias", "mais-de-1-ano"],
)
def test_periodo_invalido_returns_422(client, cenario, check_in, check_out):
    resposta = pedir(
        client, cenario, check_in=check_in.isoformat(), check_out=check_out.isoformat()
    )
    assert resposta.status_code == 422


def test_hospede_inexistente_returns_404(client, cenario):
    resposta = pedir(
        client, cenario, hospede_id="00000000-0000-0000-0000-000000000000"
    )
    assert resposta.status_code == 404


def pedido_sem_hospede(cenario):
    pedido = dados_reserva(cenario)
    del pedido["hospede_id"]
    return pedido


def test_sem_hospede_id_usa_o_perfil_do_usuario_logado(client, cenario, criar_usuario):
    _, cabecalho = criar_usuario("maria@teste.com", "Maria")
    perfil = criar_hospede(
        client, cpf="98765432100", email="maria@teste.com", headers=cabecalho
    ).json()

    resposta = client.post(
        "/api/v1/reservas", json=pedido_sem_hospede(cenario), headers=cabecalho
    )

    assert resposta.status_code == 202
    assert resposta.json()["hospede"]["id"] == perfil["id"]


def test_sem_hospede_id_e_sem_perfil_returns_404(client, cenario, criar_usuario):
    _, cabecalho = criar_usuario("sem.perfil@teste.com")
    resposta = client.post(
        "/api/v1/reservas", json=pedido_sem_hospede(cenario), headers=cabecalho
    )
    assert resposta.status_code == 404
    assert "Cadastre seu perfil" in resposta.json()["detail"]


def test_administrador_precisa_informar_o_hospede(client, cenario):
    resposta = client.post("/api/v1/reservas", json=pedido_sem_hospede(cenario))
    assert resposta.status_code == 422


def test_quarto_inexistente_returns_404(client, cenario):
    resposta = pedir(client, cenario, quarto_id="00000000-0000-0000-0000-000000000000")
    assert resposta.status_code == 404


def test_idempotency_key_devolve_a_mesma_reserva(client, cenario, mensageria_falsa):
    cabecalho = {"Idempotency-Key": "pedido-123"}
    primeira = pedir(client, cenario, headers=cabecalho)
    segunda = pedir(client, cenario, headers=cabecalho)

    assert primeira.status_code == segunda.status_code == 202
    assert primeira.json()["id"] == segunda.json()["id"]
    assert len(client.get("/api/v1/reservas").json()) == 1
    solicitacoes = [m for m in mensageria_falsa if m["fila"] == "solicitacoes-reserva"]
    assert len(solicitacoes) == 1


def test_solicitacao_repetida_sem_chave_returns_409(client, cenario):
    assert pedir(client, cenario).status_code == 202
    resposta = pedir(client, cenario)
    assert resposta.status_code == 409


def test_worker_confirma_e_os_eventos_de_auditoria_saem_em_ordem(
    client, cenario, processar_fila, mensageria_falsa
):
    reserva = pedir(client, cenario).json()

    assert processar_fila() == ["confirmada"]

    status = status_de(client, reserva["id"])
    assert status["status"] == "confirmada"
    assert [h["status_novo"] for h in status["historico"]] == [
        "pendente",
        "em_fila",
        "processando",
        "confirmada",
    ]
    assert status["historico"][-1]["evento"] == "PAGAMENTO_APROVADO"
    assert client.get(f"/api/v1/reservas/{reserva['id']}").json()["status"] == (
        "confirmada"
    )

    # O PAGAMENTO_APROVADO e o aviso de confirmacao por e-mail saem do outbox
    # na proxima rodada do despachante.
    assert asyncio.run(outbox_service.despachar_pendentes()) == 2
    eventos = [
        m["corpo"]["evento"]
        for m in mensageria_falsa
        if m["fila"] == "auditoria-reservas"
    ]
    assert eventos == ["RESERVA_SOLICITADA", "RESERVA_EM_FILA", "PAGAMENTO_APROVADO"]
    avisos = [m["corpo"]["tipo"] for m in mensageria_falsa if m["fila"] == "notificacoes-email"]
    assert avisos == ["RESERVA_CONFIRMADA"]


def test_dois_pedidos_para_o_mesmo_quarto_so_um_e_confirmado(
    client, cenario, criar_usuario, processar_fila
):
    _, cabecalho_maria = criar_usuario("maria@teste.com", "Maria")
    maria = criar_hospede(
        client, cpf="98765432100", email="maria@teste.com", headers=cabecalho_maria
    ).json()

    primeira = pedir(client, cenario)
    segunda = pedir(client, cenario, headers=cabecalho_maria, hospede_id=maria["id"])
    assert primeira.status_code == segunda.status_code == 202

    assert processar_fila() == ["confirmada", "sem_vaga"]
    assert status_de(client, primeira.json()["id"])["status"] == "confirmada"
    recusada = status_de(client, segunda.json()["id"], headers=cabecalho_maria)
    assert recusada["status"] == "recusada"
    assert recusada["motivo_recusa"] == "sem_vaga"


def test_pagamento_recusado_fica_visivel_e_libera_o_quarto(
    client, cenario, processar_fila
):
    reserva = pedir(client, cenario).json()
    gateway_com_limite_baixo = GatewayPagamentoSimulado(limite_aprovacao=Decimal("100"))

    assert processar_fila(gateway_com_limite_baixo) == ["pagamento_recusado"]

    status = status_de(client, reserva["id"])
    assert status["status"] == "recusada"
    assert status["motivo_recusa"] == "pagamento_recusado"
    assert "limite" in status["historico"][-1]["detalhe"]

    assert pedir(client, cenario).status_code == 202
    assert processar_fila() == ["confirmada"]


def test_rabbitmq_fora_do_ar_ainda_aceita_e_reenvia_depois(
    client, cenario, db_session, monkeypatch, mensageria_falsa
):
    publicador_normal = rabbitmq.abrir_publicador

    @asynccontextmanager
    async def broker_fora_do_ar():
        raise ConnectionRefusedError("RabbitMQ fora do ar")
        yield  # pragma: no cover

    monkeypatch.setattr(rabbitmq, "abrir_publicador", broker_fora_do_ar)
    resposta = pedir(client, cenario)

    assert resposta.status_code == 202
    reserva_id = resposta.json()["id"]
    assert status_de(client, reserva_id)["status"] == "pendente"
    db_session.expire_all()
    pendentes = OutboxRepository(db_session).listar_pendentes()
    assert [m.fila for m in pendentes] == ["auditoria-reservas", "solicitacoes-reserva"]
    assert pendentes[0].tentativas == 1
    assert "fora do ar" in pendentes[0].ultimo_erro
    assert mensageria_falsa == []

    monkeypatch.setattr(rabbitmq, "abrir_publicador", publicador_normal)
    assert asyncio.run(outbox_service.despachar_pendentes()) == 3
    assert status_de(client, reserva_id)["status"] == "em_fila"


def test_listar_quartos_disponiveis_exclui_quarto_confirmado(
    client, cenario, processar_fila
):
    criar_quarto(client, cenario["hotel"]["id"], numero="102")
    pedir(client, cenario)
    parametros = {
        "hotel_id": cenario["hotel"]["id"],
        "check_in": CHECK_IN.isoformat(),
        "check_out": CHECK_OUT.isoformat(),
    }

    def numeros_disponiveis():
        resposta = client.get("/api/v1/quartos/disponiveis", params=parametros)
        assert resposta.status_code == 200
        return [quarto["numero"] for quarto in resposta.json()]

    # Pedido ainda na fila nao ocupa o quarto: quem decide e o worker.
    assert numeros_disponiveis() == ["101", "102"]
    processar_fila()
    assert numeros_disponiveis() == ["102"]


def test_filtrar_reservas_por_status(client, cenario):
    pedir(client, cenario)
    assert len(client.get("/api/v1/reservas", params={"status": "em_fila"}).json()) == 1
    assert client.get("/api/v1/reservas", params={"status": "cancelada"}).json() == []
    assert client.get("/api/v1/reservas", params={"status": "xyz"}).status_code == 422


def test_servicos_adicionais_entram_no_total(client, cenario):
    cafe = client.post(
        "/api/v1/servicos-adicionais",
        json={"nome": "Cafe da manha", "preco": "30.00", "cobranca": "por_noite"},
    ).json()
    traslado = client.post(
        "/api/v1/servicos-adicionais",
        json={"nome": "Traslado", "preco": "80.00", "cobranca": "por_estadia"},
    ).json()

    resposta = pedir(
        client,
        cenario,
        adultos=2,
        servicos=[
            {"servico_id": cafe["id"], "quantidade": 2},
            {"servico_id": traslado["id"]},
        ],
    )

    assert resposta.status_code == 202
    corpo = resposta.json()
    # 3 noites x 150 + cafe (2 pessoas x 3 noites x 30) + traslado.
    assert Decimal(corpo["valor_total"]) == Decimal("710.00")
    assert {s["nome"]: Decimal(s["valor_total"]) for s in corpo["servicos"]} == {
        "Cafe da manha": Decimal("180.00"),
        "Traslado": Decimal("80.00"),
    }


def test_servico_desativado_nao_pode_ser_contratado(client, cenario):
    spa = client.post(
        "/api/v1/servicos-adicionais", json={"nome": "Spa", "preco": "120.00"}
    ).json()
    assert client.delete(f"/api/v1/servicos-adicionais/{spa['id']}").status_code == 204

    resposta = pedir(client, cenario, servicos=[{"servico_id": spa["id"]}])
    assert resposta.status_code == 404


def test_buscar_reserva_inexistente_returns_404(client):
    resposta = client.get("/api/v1/reservas/00000000-0000-0000-0000-000000000000")
    assert resposta.status_code == 404


def test_status_de_reserva_inexistente_returns_404(client):
    resposta = client.get(
        "/api/v1/reservas/00000000-0000-0000-0000-000000000000/status"
    )
    assert resposta.status_code == 404


def test_orcamento_usa_preco_da_reserva_sem_gerar_solicitacao(client, cenario):
    payload = dados_reserva(cenario, adultos=3, tipo_tarifa="nao_reembolsavel")
    url = "/api/v1/reservas"
    cotacao = client.post(f"{url}/orcamento", json=payload)
    assert cotacao.status_code == 200, cotacao.text
    assert client.get(url).json() == []

    reserva = client.post(url, json=payload)
    assert reserva.status_code == 202, reserva.text
    assert cotacao.json()["valor_total"] == reserva.json()["valor_total"]
    assert cotacao.json()["detalhamento_preco"] == reserva.json()["detalhamento_preco"]


def test_auditoria_requer_administrador(client, criar_usuario):
    _, headers = criar_usuario(email="hospede-auditoria@example.com")
    resposta = client.get("/api/v1/reservas/auditoria", headers=headers)
    assert resposta.status_code == 403



def test_auditoria_admin_filtra_eventos_por_reserva(client):
    reserva_id = str(uuid.uuid4())
    eventos = [{"reserva_id": reserva_id, "evento": "RESERVA_CRIADA"}]
    mongo = MagicMock()
    cursor = mongo.historico_auditoria.find.return_value
    cursor.sort.return_value.limit.return_value.to_list = AsyncMock(return_value=eventos)
    app.dependency_overrides[get_mongo_db] = lambda: mongo
    try:
        resposta = client.get(
            "/api/v1/reservas/auditoria",
            params={"reserva_id": reserva_id, "limite": 10},
        )
    finally:
        app.dependency_overrides.pop(get_mongo_db, None)

    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == eventos
    mongo.historico_auditoria.find.assert_called_once_with(
        {"reserva_id": reserva_id}, {"_id": 0}
    )
    cursor.sort.return_value.limit.assert_called_once_with(10)
