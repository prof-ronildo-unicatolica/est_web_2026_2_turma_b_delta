"""Avisos por e-mail: o que entra na fila notificacoes-email, como vira e-mail
e como o notificacao-worker envia (sem repetir e sem perder)."""

import asyncio
import json
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import OperationalError

from app.core import correio, rabbitmq, relogio
from app.core.config import settings
from app.models.notificacao import NotificacaoEnviada
from app.services import outbox_service
from app.services.notificacoes import AvisoInvalidoError, montar_email
from app.services.pagamento import GatewayPagamentoSimulado
from app.workers import notificacao_worker
from app.workers.reserva_worker import tratar_liberacao

HOJE = relogio.hoje()
CHECK_IN = HOJE + timedelta(days=10)
CHECK_OUT = CHECK_IN + timedelta(days=2)


@pytest.fixture(autouse=True)
def autenticar_como_admin(client, admin_client):
    client.headers.update(admin_client.headers)


@pytest.fixture
def cenario(client, criar_usuario):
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
    # A Maria cadastra o proprio perfil; o administrador reserva para ela.
    _, maria = criar_usuario("maria@teste.com", "Maria da Silva")
    hospede = client.post(
        "/api/v1/hospedes",
        json={
            "nome": "Maria da Silva",
            "cpf": "12345678901",
            "email": "maria@teste.com",
        },
        headers=maria,
    ).json()
    return {"quarto": quarto, "hospede": hospede}


def reservar(client, cenario):
    resposta = client.post(
        "/api/v1/reservas",
        json={
            "hospede_id": cenario["hospede"]["id"],
            "quarto_id": cenario["quarto"]["id"],
            "check_in": CHECK_IN.isoformat(),
            "check_out": CHECK_OUT.isoformat(),
        },
    )
    assert resposta.status_code == 202, resposta.text
    return resposta.json()


def cancelar(client, reserva_id):
    resposta = client.patch(f"/api/v1/reservas/{reserva_id}/cancelar")
    assert resposta.status_code == 200, resposta.text


def avisos_publicados(mensageria_falsa):
    """Publica o que ficou no outbox (papel do despachante) e devolve os avisos."""
    asyncio.run(outbox_service.despachar_pendentes())
    return [
        m["corpo"]
        for m in mensageria_falsa
        if m["fila"] == rabbitmq.FILA_NOTIFICACOES_EMAIL
    ]


# --- o que entra na fila -------------------------------------------------------


def test_confirmacao_gera_um_aviso_com_os_dados_da_reserva(
    client, cenario, processar_fila, mensageria_falsa
):
    reserva = reservar(client, cenario)
    # Pendente e em fila ainda nao viram e-mail.
    assert avisos_publicados(mensageria_falsa) == []

    assert processar_fila() == ["confirmada"]
    [aviso] = avisos_publicados(mensageria_falsa)

    assert aviso["tipo"] == "RESERVA_CONFIRMADA"
    assert (aviso["para"], aviso["nome"]) == ("maria@teste.com", "Maria da Silva")
    assert (aviso["hotel"], aviso["quarto"]) == ("Hotel Delta", "101")
    assert (aviso["check_in"], aviso["check_out"]) == (
        CHECK_IN.isoformat(),
        CHECK_OUT.isoformat(),
    )
    assert Decimal(aviso["valor_total"]) == Decimal("300.00")
    assert aviso["reserva_id"] == reserva["id"]
    assert aviso["cancelamento_gratuito_ate"] is not None
    # O id da mensagem e o evento_id do aviso: e com ele que o worker nao repete.
    mensagem = next(
        m for m in mensageria_falsa if m["fila"] == rabbitmq.FILA_NOTIFICACOES_EMAIL
    )
    assert mensagem["message_id"] == aviso["evento_id"]


def test_recusa_gera_aviso_com_o_motivo(
    client, cenario, processar_fila, mensageria_falsa
):
    reservar(client, cenario)
    limite_baixo = GatewayPagamentoSimulado(limite_aprovacao=Decimal("100"))

    assert processar_fila(limite_baixo) == ["pagamento_recusado"]

    [aviso] = avisos_publicados(mensageria_falsa)
    assert aviso["tipo"] == "RESERVA_RECUSADA"
    assert aviso["motivo_recusa"] == "pagamento_recusado"


def test_cancelamento_gera_aviso_com_multa_e_reembolso(
    client, cenario, processar_fila, mensageria_falsa
):
    reserva = reservar(client, cenario)
    processar_fila()

    cancelar(client, reserva["id"])

    avisos = avisos_publicados(mensageria_falsa)
    assert [aviso["tipo"] for aviso in avisos] == [
        "RESERVA_CONFIRMADA",
        "RESERVA_CANCELADA",
    ]
    assert Decimal(avisos[-1]["valor_multa"]) == 0
    assert Decimal(avisos[-1]["valor_reembolso"]) == Decimal("300.00")


def test_vaga_liberada_avisa_quem_esta_na_fila_de_espera(
    client, cenario, processar_fila, mensageria_falsa, criar_usuario
):
    reserva = reservar(client, cenario)
    processar_fila()
    _, ana = criar_usuario("ana@teste.com", "Ana Souza")
    inscricao = client.post(
        "/api/v1/fila-espera",
        json={
            "quarto_id": cenario["quarto"]["id"],
            "check_in": CHECK_IN.isoformat(),
            "check_out": CHECK_OUT.isoformat(),
        },
        headers=ana,
    )
    assert inscricao.status_code == 200, inscricao.text

    cancelar(client, reserva["id"])
    liberacao = next(
        m["corpo"]
        for m in mensageria_falsa
        if m["fila"] == rabbitmq.FILA_QUARTO_LIBERADO
    )
    mensagem = SimpleNamespace(body=json.dumps(liberacao).encode(), ack=AsyncMock())
    asyncio.run(tratar_liberacao(mensagem))
    mensagem.ack.assert_awaited_once()

    [vaga] = [
        aviso
        for aviso in avisos_publicados(mensageria_falsa)
        if aviso["tipo"] == "VAGA_LIBERADA"
    ]
    assert (vaga["para"], vaga["nome"]) == ("ana@teste.com", "Ana Souza")
    assert (vaga["hotel"], vaga["quarto"]) == ("Hotel Delta", "101")
    assert (vaga["check_in"], vaga["check_out"]) == (
        CHECK_IN.isoformat(),
        CHECK_OUT.isoformat(),
    )


# --- como o aviso vira e-mail ----------------------------------------------------

AVISO_BASE = {
    "evento_id": "1b4e28ba-2fa1-11d2-883f-0016d3cca427",
    "para": "maria@teste.com",
    "nome": "Maria da Silva",
    "reserva_id": "codigo-123",
    "hotel": "Hotel Delta",
    "quarto": "101",
    "check_in": "2027-03-10",
    "check_out": "2027-03-12",
    "valor_total": "1234.50",
}


def test_email_de_confirmacao():
    email = montar_email(
        {
            **AVISO_BASE,
            "tipo": "RESERVA_CONFIRMADA",
            "cancelamento_gratuito_ate": "2027-03-08T14:00:00-03:00",
        }
    )

    assert email.destinatario == "maria@teste.com"
    assert email.assunto == "Reserva confirmada - Hotel Delta"
    for trecho in (
        "Olá, Maria da Silva!",
        "Entrada: 10/03/2027 (a partir das 14h)",
        "Saída: 12/03/2027 (até as 12h)",
        "Valor total: R$ 1.234,50",
        "Código da reserva: codigo-123",
        "Cancelamento gratuito até 08/03/2027 às 14:00 (horário do hotel).",
    ):
        assert trecho in email.texto


def test_confirmacao_nao_reembolsavel_avisa_que_nao_devolve():
    email = montar_email(
        {**AVISO_BASE, "tipo": "RESERVA_CONFIRMADA", "cancelamento_gratuito_ate": None}
    )
    assert "Tarifa não reembolsável" in email.texto


@pytest.mark.parametrize(
    ("motivo", "trecho", "sem_cobranca"),
    [
        ("sem_vaga", "já foi reservado por outra pessoa", True),
        ("pagamento_recusado", "o pagamento não foi aprovado", True),
        ("pagamento_indisponivel", "estava indisponível", True),
        # Pode acontecer depois do pagamento aprovado: o e-mail nao promete nada.
        ("erro_processamento", "erro ao processar", False),
        (None, "não foi possível concluir o pedido", False),
    ],
)
def test_email_de_recusa_explica_o_motivo(motivo, trecho, sem_cobranca):
    email = montar_email(
        {**AVISO_BASE, "tipo": "RESERVA_RECUSADA", "motivo_recusa": motivo}
    )

    assert email.assunto == "Não foi possível confirmar sua reserva - Hotel Delta"
    assert trecho in email.texto
    assert ("Nenhum valor foi cobrado." in email.texto) is sem_cobranca


def test_email_de_cancelamento_mostra_multa_e_reembolso():
    email = montar_email(
        {
            **AVISO_BASE,
            "tipo": "RESERVA_CANCELADA",
            "valor_multa": "150.00",
            "valor_reembolso": "1084.50",
        }
    )

    assert email.assunto == "Reserva cancelada - Hotel Delta"
    assert "Multa: R$ 150,00" in email.texto
    assert "Reembolso: R$ 1.084,50" in email.texto


def test_email_de_vaga_liberada_tem_o_link_da_busca(monkeypatch):
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:5173/")

    email = montar_email({**AVISO_BASE, "tipo": "VAGA_LIBERADA"})

    assert email.assunto == "Vaga liberada - Hotel Delta"
    assert "Olá, Maria da Silva!" in email.texto
    assert "Quarto: 101" in email.texto
    assert "Entrada: 10/03/2027 (a partir das 14h)" in email.texto
    assert "Saída: 12/03/2027 (até as 12h)" in email.texto
    assert "Reserve em: http://localhost:5173/#busca-hoteis" in email.texto


@pytest.mark.parametrize(
    "aviso",
    [
        {**AVISO_BASE, "tipo": "DESCONHECIDO"},
        {"tipo": "RESERVA_CONFIRMADA"},
        {**AVISO_BASE, "tipo": "RESERVA_CANCELADA", "check_in": "amanha"},
    ],
    ids=["tipo-desconhecido", "sem-dados", "data-invalida"],
)
def test_aviso_invalido(aviso):
    with pytest.raises(AvisoInvalidoError):
        montar_email(aviso)


# --- o worker ------------------------------------------------------------------

AVISO_DE_CANCELAMENTO = {
    **AVISO_BASE,
    "tipo": "RESERVA_CANCELADA",
    "valor_multa": "0.00",
    "valor_reembolso": "300.00",
}


def mensagem_com(corpo: bytes):
    return SimpleNamespace(
        body=corpo,
        message_id="mensagem-1",
        ack=AsyncMock(),
        reject=AsyncMock(),
        nack=AsyncMock(),
    )


@pytest.fixture
def caixa_de_saida(monkeypatch):
    enviados = []

    def enviar(destinatario, assunto, texto):
        enviados.append((destinatario, assunto))
        return True

    monkeypatch.setattr(correio, "enviar_email", enviar)
    return enviados


def test_worker_envia_e_nao_repete_mensagem_entregue_duas_vezes(
    caixa_de_saida, db_session
):
    for _ in range(2):
        mensagem = mensagem_com(json.dumps(AVISO_DE_CANCELAMENTO).encode())
        asyncio.run(notificacao_worker.tratar_mensagem(mensagem))
        mensagem.ack.assert_awaited_once()

    assert caixa_de_saida == [("maria@teste.com", "Reserva cancelada - Hotel Delta")]
    registro = db_session.query(NotificacaoEnviada).one()
    assert str(registro.evento_id) == AVISO_BASE["evento_id"]
    assert registro.tipo == "RESERVA_CANCELADA"


def test_worker_tenta_de_novo_quando_o_servidor_de_email_falha(monkeypatch, db_session):
    respostas = iter([False, True])
    monkeypatch.setattr(correio, "enviar_email", lambda *dados: next(respostas))
    mensagem = mensagem_com(json.dumps(AVISO_DE_CANCELAMENTO).encode())

    asyncio.run(notificacao_worker.tratar_mensagem(mensagem, espera=0))

    mensagem.ack.assert_awaited_once()
    assert db_session.query(NotificacaoEnviada).count() == 1


def test_worker_manda_para_o_descarte_depois_das_tentativas(monkeypatch, db_session):
    tentativas = []
    monkeypatch.setattr(
        correio, "enviar_email", lambda *dados: tentativas.append(dados) or False
    )
    mensagem = mensagem_com(json.dumps(AVISO_DE_CANCELAMENTO).encode())

    asyncio.run(notificacao_worker.tratar_mensagem(mensagem, espera=0))

    mensagem.reject.assert_awaited_once_with(requeue=False)
    mensagem.ack.assert_not_awaited()
    assert len(tentativas) == notificacao_worker.TENTATIVAS_DE_ENVIO
    # Nada registrado: se a mensagem voltar da fila de descarte, o e-mail sai.
    assert db_session.query(NotificacaoEnviada).count() == 0


@pytest.mark.parametrize(
    "corpo",
    [
        b"nao e json",
        json.dumps([1, 2]).encode(),
        json.dumps({**AVISO_DE_CANCELAMENTO, "tipo": "DESCONHECIDO"}).encode(),
        json.dumps({**AVISO_DE_CANCELAMENTO, "evento_id": "sem-formato"}).encode(),
    ],
    ids=["texto", "lista", "tipo-desconhecido", "evento-id-invalido"],
)
def test_worker_descarta_aviso_invalido(caixa_de_saida, corpo):
    mensagem = mensagem_com(corpo)

    asyncio.run(notificacao_worker.tratar_mensagem(mensagem))

    mensagem.reject.assert_awaited_once_with(requeue=False)
    assert caixa_de_saida == []


def test_worker_devolve_o_aviso_para_a_fila_se_o_banco_cair():
    def banco_fora_do_ar(_aviso):
        raise OperationalError("SELECT 1", {}, Exception("conexao recusada"))

    mensagem = mensagem_com(json.dumps(AVISO_DE_CANCELAMENTO).encode())
    asyncio.run(
        notificacao_worker.tratar_mensagem(
            mensagem, enviar=banco_fora_do_ar, espera_banco=0
        )
    )

    mensagem.nack.assert_awaited_once_with(requeue=True)


def test_fila_de_avisos_tem_fila_de_descarte():
    assert rabbitmq.FILA_NOTIFICACOES_EMAIL in rabbitmq.FILAS_COM_DESCARTE
