import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import OperationalError

from app.core import rabbitmq, relogio
from app.core.config import settings
from app.models.hotel import Cidade, Hotel
from app.models.outbox import MensagemOutbox
from app.models.reserva import HistoricoReserva, Reserva
from app.models.usuario import Usuario
from app.repositories.outbox_repository import OutboxRepository
from app.repositories.reserva_repository import ReservaRepository
from app.services import outbox_service
from app.services.pagamento import (
    GatewayPagamentoSimulado,
    PagamentoIndisponivelError,
    PagamentoRecusadoError,
)
from app.services.processamento_reserva import (
    MensagemInvalidaError,
    ler_reserva_id,
    processar_solicitacao,
)
from app.services.reserva_service import (
    HospedeService,
    PedidoReserva,
    QuartoService,
    ReservaService,
)
from app.workers import reserva_worker

CHECK_IN = relogio.hoje() + timedelta(days=10)
CHECK_OUT = CHECK_IN + timedelta(days=3)


class GatewayAprova:
    def __init__(self):
        self.chamadas = []

    def cobrar(self, referencia, valor):
        self.chamadas.append((referencia, valor))
        return "PAG-TESTE"


class GatewayInstavel:
    """Falha `falhas` vezes com erro temporario e depois aprova."""

    def __init__(self, falhas):
        self.falhas = falhas
        self.chamadas = 0

    def cobrar(self, referencia, valor):
        self.chamadas += 1
        if self.chamadas <= self.falhas:
            raise PagamentoIndisponivelError("timeout no gateway")
        return "PAG-INSTAVEL"


class GatewayQueDerruba:
    def cobrar(self, referencia, valor):
        raise RuntimeError("o processo do worker caiu no meio da cobranca")


class MensagemFalsa:
    def __init__(self, corpo: bytes):
        self.body = corpo
        self.message_id = "mensagem-teste"
        self.desfecho = None

    async def ack(self):
        self.desfecho = "ack"

    async def reject(self, requeue=False):
        self.desfecho = "reject e volta" if requeue else "reject para o descarte"

    async def nack(self, requeue=True):
        self.desfecho = "nack e volta" if requeue else "nack para o descarte"


@pytest.fixture
def dados(db_session):
    cidade = Cidade(nome="Quixada")
    hotel = Hotel(nome="Hotel Delta", cidade=cidade)
    db_session.add_all([cidade, hotel])
    db_session.commit()
    quarto = QuartoService(db_session).criar(
        hotel_id=hotel.id,
        numero="101",
        tipo="standard",
        capacidade=2,
        preco_diaria=Decimal("150.00"),
    )

    def novo_hospede(email, cpf):
        usuario = Usuario(nome=email, email=email, senha_hash="x", is_admin=False)
        db_session.add(usuario)
        db_session.commit()
        return HospedeService(db_session).criar(
            nome="Hospede de Teste",
            cpf=cpf,
            email=email,
            telefone=None,
            usuario_id=usuario.id,
        )

    return SimpleNamespace(
        quarto=quarto,
        joao=novo_hospede("joao@teste.com", "12345678901"),
        maria=novo_hospede("maria@teste.com", "98765432100"),
    )


def solicitar(db_session, dados, hospede=None, **campos) -> uuid.UUID:
    hospede = hospede or dados.joao
    reserva = ReservaService(db_session).solicitar(
        usuario_id=hospede.usuario_id,
        pedido=PedidoReserva(
            hospede_id=hospede.id,
            quarto_id=dados.quarto.id,
            check_in=CHECK_IN,
            check_out=CHECK_OUT,
            **campos,
        ),
    )
    return reserva.id


def recarregar(db_session, reserva_id) -> Reserva:
    db_session.expire_all()
    return db_session.get(Reserva, reserva_id)


def historico(db_session, reserva_id) -> list[str]:
    return [
        item.status_novo
        for item in db_session.query(HistoricoReserva)
        .filter(HistoricoReserva.reserva_id == reserva_id)
        .order_by(HistoricoReserva.id)
    ]


def eventos_no_outbox(db_session) -> list[str]:
    return [
        mensagem.payload["evento"]
        for mensagem in db_session.query(MensagemOutbox).order_by(MensagemOutbox.id)
        if mensagem.fila == rabbitmq.FILA_AUDITORIA_RESERVAS
    ]


def test_confirma_grava_o_pagamento_e_o_evento_de_auditoria(db_session, dados):
    reserva_id = solicitar(db_session, dados)
    gateway = GatewayAprova()

    assert processar_solicitacao(db_session, reserva_id, gateway) == "confirmada"

    reserva = recarregar(db_session, reserva_id)
    assert reserva.status == "confirmada"
    assert reserva.pagamento_referencia == "PAG-TESTE"
    assert gateway.chamadas == [(str(reserva_id), Decimal("450.00"))]
    assert historico(db_session, reserva_id) == ["pendente", "processando", "confirmada"]
    assert eventos_no_outbox(db_session) == ["RESERVA_SOLICITADA", "PAGAMENTO_APROVADO"]


def test_reentrega_de_mensagem_ja_processada_nao_cobra_de_novo(db_session, dados):
    reserva_id = solicitar(db_session, dados)
    gateway = GatewayAprova()
    processar_solicitacao(db_session, reserva_id, gateway)

    assert processar_solicitacao(db_session, reserva_id, gateway) == "ignorada"
    assert len(gateway.chamadas) == 1
    assert historico(db_session, reserva_id) == ["pendente", "processando", "confirmada"]
    assert eventos_no_outbox(db_session).count("PAGAMENTO_APROVADO") == 1


def test_retoma_reserva_que_ficou_em_processamento_quando_o_worker_caiu(
    db_session, dados
):
    reserva_id = solicitar(db_session, dados)
    with pytest.raises(RuntimeError):
        processar_solicitacao(db_session, reserva_id, GatewayQueDerruba())
    # A vaga ja estava segura quando o worker caiu.
    assert recarregar(db_session, reserva_id).status == "processando"

    gateway = GatewayAprova()
    assert processar_solicitacao(db_session, reserva_id, gateway) == "confirmada"
    assert len(gateway.chamadas) == 1


def test_mesmo_quarto_e_periodo_confirma_so_o_primeiro(db_session, dados):
    primeira = solicitar(db_session, dados)
    segunda = solicitar(db_session, dados, hospede=dados.maria)

    assert processar_solicitacao(db_session, primeira, GatewayAprova()) == "confirmada"
    assert processar_solicitacao(db_session, segunda, GatewayAprova()) == "sem_vaga"
    recusada = recarregar(db_session, segunda)
    assert recusada.status == "recusada"
    assert recusada.motivo_recusa == "sem_vaga"


def test_pagamento_recusado_libera_a_vaga(db_session, dados):
    reserva_id = solicitar(db_session, dados)
    gateway = GatewayPagamentoSimulado(limite_aprovacao=Decimal("100.00"))

    assert processar_solicitacao(db_session, reserva_id, gateway) == "pagamento_recusado"

    reserva = recarregar(db_session, reserva_id)
    assert reserva.status == "recusada"
    assert reserva.motivo_recusa == "pagamento_recusado"
    assert not ReservaRepository(db_session).existe_conflito(
        dados.quarto.id, CHECK_IN, CHECK_OUT
    )


def test_falha_temporaria_do_gateway_tenta_de_novo_com_espera_crescente(
    db_session, dados
):
    reserva_id = solicitar(db_session, dados)
    esperas = []
    gateway = GatewayInstavel(falhas=2)

    resultado = processar_solicitacao(
        db_session, reserva_id, gateway, esperar=esperas.append
    )

    assert resultado == "confirmada"
    assert gateway.chamadas == 3
    assert esperas == [0.5, 1.0]


def test_gateway_fora_do_ar_em_todas_as_tentativas_recusa(db_session, dados):
    reserva_id = solicitar(db_session, dados)
    esperas = []

    resultado = processar_solicitacao(
        db_session, reserva_id, GatewayInstavel(falhas=99), esperar=esperas.append
    )

    assert resultado == "pagamento_indisponivel"
    assert esperas == [0.5, 1.0]
    reserva = recarregar(db_session, reserva_id)
    assert reserva.status == "recusada"
    assert reserva.motivo_recusa == "pagamento_indisponivel"


def test_reserva_cancelada_antes_do_processamento_e_ignorada(db_session, dados):
    reserva_id = solicitar(db_session, dados)
    ReservaService(db_session).cancelar(reserva_id)

    assert processar_solicitacao(db_session, reserva_id, GatewayAprova()) == "ignorada"
    assert recarregar(db_session, reserva_id).status == "cancelada"


def test_reserva_inexistente_e_mensagem_impossivel_de_processar(db_session):
    with pytest.raises(MensagemInvalidaError):
        processar_solicitacao(db_session, uuid.uuid4(), GatewayAprova())


@pytest.mark.parametrize(
    "corpo",
    [b"nao e json", b"[]", b"{}", b'{"reserva_id": "abc"}', b'{"reserva_id": null}'],
)
def test_ler_reserva_id_recusa_mensagens_malformadas(corpo):
    with pytest.raises(MensagemInvalidaError):
        ler_reserva_id(corpo)


def test_ler_reserva_id_aceita_mensagem_valida():
    reserva_id = uuid.uuid4()
    assert ler_reserva_id(f'{{"reserva_id": "{reserva_id}"}}'.encode()) == reserva_id


def tratar(mensagem, processar):
    asyncio.run(
        reserva_worker.tratar_mensagem(mensagem, processar=processar, espera_banco=0)
    )
    return mensagem.desfecho


def corpo_de(reserva_id) -> bytes:
    return f'{{"reserva_id": "{reserva_id}"}}'.encode()


def test_worker_confirma_a_mensagem_so_depois_de_processar():
    assert tratar(MensagemFalsa(corpo_de(uuid.uuid4())), lambda _id: "confirmada") == (
        "ack"
    )


def test_mensagem_malformada_vai_para_a_fila_de_descarte():
    def nunca_chamado(_id):
        raise AssertionError("nao deveria processar")

    assert tratar(MensagemFalsa(b"lixo"), nunca_chamado) == "reject para o descarte"


def test_mensagem_de_reserva_inexistente_vai_para_a_fila_de_descarte():
    def reserva_sumiu(reserva_id):
        raise MensagemInvalidaError(f"A reserva '{reserva_id}' nao existe.")

    assert tratar(MensagemFalsa(corpo_de(uuid.uuid4())), reserva_sumiu) == (
        "reject para o descarte"
    )


def test_banco_fora_do_ar_devolve_a_mensagem_para_a_fila():
    def banco_fora(_id):
        raise OperationalError("SELECT 1", {}, ConnectionError("conexao recusada"))

    assert tratar(MensagemFalsa(corpo_de(uuid.uuid4())), banco_fora) == "nack e volta"


def test_erro_inesperado_recusa_a_reserva_e_descarta_a_mensagem(db_session, dados):
    reserva_id = solicitar(db_session, dados)

    def com_defeito(_id):
        raise ValueError("bug no processamento")

    assert tratar(MensagemFalsa(corpo_de(reserva_id)), com_defeito) == (
        "reject para o descarte"
    )
    reserva = recarregar(db_session, reserva_id)
    assert reserva.status == "recusada"
    assert reserva.motivo_recusa == "erro_processamento"


def test_worker_processa_de_ponta_a_ponta_com_o_banco(
    db_session, dados, monkeypatch
):
    monkeypatch.setattr(settings, "PAGAMENTO_ATRASO_SEGUNDOS", 0)
    reserva_id = solicitar(db_session, dados)

    assert tratar(MensagemFalsa(corpo_de(reserva_id)), reserva_worker.processar) == (
        "ack"
    )
    assert recarregar(db_session, reserva_id).status == "confirmada"


def test_despachante_publica_em_ordem_e_marca_em_fila(
    db_session, dados, mensageria_falsa
):
    reserva_id = solicitar(db_session, dados)

    assert asyncio.run(outbox_service.despachar_pendentes()) == 3

    assert [(m["fila"], m["corpo"].get("evento")) for m in mensageria_falsa] == [
        ("auditoria-reservas", "RESERVA_SOLICITADA"),
        ("solicitacoes-reserva", None),
        ("auditoria-reservas", "RESERVA_EM_FILA"),
    ]
    assert all(m["message_id"] for m in mensageria_falsa)
    assert recarregar(db_session, reserva_id).status == "em_fila"
    assert OutboxRepository(db_session).listar_pendentes() == []


def test_despachante_sem_pendencias_nem_abre_conexao(db_session, monkeypatch):
    @asynccontextmanager
    async def nao_deveria_conectar():
        raise AssertionError("abriu conexao sem ter o que publicar")
        yield  # pragma: no cover

    monkeypatch.setattr(rabbitmq, "abrir_publicador", nao_deveria_conectar)
    assert asyncio.run(outbox_service.despachar_pendentes()) == 0


def test_falha_no_meio_da_publicacao_desfaz_o_em_fila_e_tenta_depois(
    db_session, dados, monkeypatch, mensageria_falsa
):
    reserva_id = solicitar(db_session, dados)
    publicador_normal = rabbitmq.abrir_publicador

    @asynccontextmanager
    async def cai_na_fila_de_solicitacoes():
        async with publicador_normal() as publicar:

            async def publicar_ou_cair(fila, corpo, message_id=None):
                if fila == rabbitmq.FILA_SOLICITACOES_RESERVA:
                    raise ConnectionResetError("conexao com o broker caiu")
                await publicar(fila, corpo, message_id)

            yield publicar_ou_cair

    monkeypatch.setattr(rabbitmq, "abrir_publicador", cai_na_fila_de_solicitacoes)
    assert asyncio.run(outbox_service.despachar_pendentes()) == 1

    assert recarregar(db_session, reserva_id).status == "pendente"
    pendente = OutboxRepository(db_session).listar_pendentes()
    assert [m.fila for m in pendente] == ["solicitacoes-reserva"]
    assert pendente[0].tentativas == 1
    assert "caiu" in pendente[0].ultimo_erro

    monkeypatch.setattr(rabbitmq, "abrir_publicador", publicador_normal)
    assert asyncio.run(outbox_service.despachar_pendentes()) == 2
    assert recarregar(db_session, reserva_id).status == "em_fila"


def test_gateway_simulado_e_idempotente_e_respeita_o_limite():
    esperas = []
    gateway = GatewayPagamentoSimulado(
        limite_aprovacao=Decimal("500.00"), atraso_segundos=0.2, esperar=esperas.append
    )

    primeiro = gateway.cobrar("reserva-1", Decimal("450.00"))
    assert gateway.cobrar("reserva-1", Decimal("450.00")) == primeiro
    assert gateway.cobrar("reserva-2", Decimal("450.00")) != primeiro
    assert primeiro.startswith("PAG-")
    assert esperas == [0.2, 0.2, 0.2]
    with pytest.raises(PagamentoRecusadoError):
        gateway.cobrar("reserva-3", Decimal("500.01"))
