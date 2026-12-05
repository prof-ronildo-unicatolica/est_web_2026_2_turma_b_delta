from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import relogio
from app.core.rabbitmq import FILA_SOLICITACOES_RESERVA
from app.models.outbox import OutboxEvento
from app.models.reserva import (
    Avaliacao,
    EventoAuditoria,
    Hospede,
    Quarto,
    Reserva,
    ReservaServico,
    StatusReserva,
    TipoTarifa,
)
from app.repositories.hotel_repository import HotelRepository
from app.repositories.outbox_repository import OutboxRepository
from app.repositories.reserva_repository import (
    AvaliacaoRepository,
    HospedeRepository,
    QuartoRepository,
    ReservaRepository,
)
from app.repositories.tarifa_repository import (
    ServicoAdicionalRepository,
    TemporadaRepository,
)
from app.services import transicoes
from app.services.precificacao import (
    ZERO,
    Orcamento,
    ServicoCobrado,
    TarifaQuarto,
    calcular_cancelamento,
    calcular_orcamento,
    fim_da_estadia,
    inicio_da_estadia,
    multiplicador_do_dia,
    prazo_cancelamento_gratuito,
    total_do_servico,
    valor_primeira_noite,
)

MAXIMO_DIARIAS = 30
ANTECEDENCIA_MAXIMA = timedelta(days=365)
# Limite da coluna Numeric(10, 2).
VALOR_MAXIMO = Decimal("99999999.99")


class RegraDeNegocioError(Exception):
    pass


class RecursoNaoEncontradoError(RegraDeNegocioError):
    pass


class ConflitoDeDadosError(RegraDeNegocioError):
    pass


class PeriodoInvalidoError(RegraDeNegocioError):
    pass


class DadosInvalidosError(RegraDeNegocioError):
    pass


class QuartoIndisponivelError(RegraDeNegocioError):
    pass


class TransicaoDeStatusInvalidaError(RegraDeNegocioError):
    pass


class AvaliacaoNaoPermitidaError(RegraDeNegocioError):
    pass


class HospedeService:
    def __init__(self, db: Session):
        self.repository = HospedeRepository(db)

    def criar(
        self,
        nome: str,
        cpf: str,
        email: str,
        telefone: str | None,
        usuario_id: uuid.UUID,
    ) -> Hospede:
        nome = nome.strip()
        email = email.strip().lower()
        if self.repository.get_by_usuario_id(usuario_id):
            raise ConflitoDeDadosError(
                "A conta ja possui um perfil de hospede."
            )
        if self.repository.get_by_cpf(cpf):
            raise ConflitoDeDadosError("Ja existe um perfil com esses dados.")
        if self.repository.get_by_email(email):
            raise ConflitoDeDadosError("Ja existe um perfil com esses dados.")
        return self.repository.create(
            nome=nome,
            cpf=cpf,
            email=email,
            telefone=telefone,
            usuario_id=usuario_id,
        )

    def buscar_do_usuario(self, usuario_id: uuid.UUID) -> Hospede:
        hospede = self.repository.get_by_usuario_id(usuario_id)
        if hospede is None:
            raise RecursoNaoEncontradoError("Perfil de hospede nao encontrado.")
        return hospede

    def listar(self) -> list[Hospede]:
        return self.repository.listar()

    def buscar(self, hospede_id: uuid.UUID) -> Hospede:
        hospede = self.repository.get_by_id(hospede_id)
        if hospede is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe hospede com id '{hospede_id}'."
            )
        return hospede


class QuartoService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = QuartoRepository(db)
        self.hoteis = HotelRepository(db)

    def criar(
        self,
        hotel_id: uuid.UUID,
        numero: str,
        tipo: str,
        capacidade: int,
        preco_diaria: Decimal,
        adultos_inclusos: int | None = None,
        valor_adulto_extra: Decimal = Decimal("0"),
        max_adultos: int | None = None,
        max_criancas: int | None = None,
    ) -> Quarto:
        numero = numero.strip()
        tipo = tipo.strip().lower()
        # Sem configuracao, a diaria cobre todos os adultos (sem cobranca extra).
        if adultos_inclusos is None:
            adultos_inclusos = capacidade
        if adultos_inclusos > capacidade:
            raise DadosInvalidosError(
                "Os adultos inclusos na diaria nao podem passar da capacidade."
            )
        if any(limite is not None and limite > capacidade for limite in (max_adultos, max_criancas)):
            raise DadosInvalidosError("Os limites por faixa não podem exceder a capacidade total.")
        if not self.hoteis.get_by_id(hotel_id):
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        if self.repository.get_by_hotel_e_numero(hotel_id, numero):
            raise ConflitoDeDadosError(
                f"O quarto '{numero}' ja esta cadastrado nesse hotel."
            )
        try:
            quarto = self.repository.create(
                hotel_id=hotel_id,
                numero=numero,
                tipo=tipo,
                capacidade=capacidade,
                max_adultos=max_adultos,
                max_criancas=max_criancas,
                preco_diaria=preco_diaria,
                adultos_inclusos=adultos_inclusos,
                valor_adulto_extra=valor_adulto_extra,
            )

            evento = OutboxEvento(
                tipo_evento="catalogo.hotel.atualizar",
                agregado_id=hotel_id,
                dados={"hotel_id": str(hotel_id)},
            )

            self.db.add(evento)
            self.db.commit()
            self.db.refresh(quarto)

            return quarto

        except Exception:
            self.db.rollback()
            raise

    def listar(self, hotel_id: uuid.UUID | None = None) -> list[Quarto]:
        if hotel_id is not None and not self.hoteis.get_by_id(hotel_id):
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        return self.repository.listar(hotel_id=hotel_id)

    def buscar(self, quarto_id: uuid.UUID) -> Quarto:
        quarto = self.repository.get_by_id(quarto_id)
        if quarto is None:
            raise RecursoNaoEncontradoError(f"Nao existe quarto com id '{quarto_id}'.")
        return quarto

    def listar_disponiveis(
        self, hotel_id: uuid.UUID, check_in: date, check_out: date
    ) -> list[Quarto]:
        validar_periodo(check_in, check_out)
        if not self.hoteis.get_by_id(hotel_id):
            raise RecursoNaoEncontradoError(f"Nao existe hotel com id '{hotel_id}'.")
        return self.repository.listar_disponiveis(hotel_id, check_in, check_out)


def validar_periodo(check_in: date, check_out: date) -> int:
    if check_out <= check_in:
        raise PeriodoInvalidoError(
            "A data de check-out deve ser posterior a data de check-in."
        )
    hoje = relogio.hoje()
    if check_in < hoje:
        raise PeriodoInvalidoError("A data de check-in nao pode estar no passado.")
    if check_in > hoje + ANTECEDENCIA_MAXIMA:
        raise PeriodoInvalidoError(
            "Reservas so podem ser feitas com ate 365 dias de antecedencia."
        )
    diarias = (check_out - check_in).days
    if diarias > MAXIMO_DIARIAS:
        raise PeriodoInvalidoError(
            f"A estadia pode ter no maximo {MAXIMO_DIARIAS} diarias."
        )
    return diarias


@dataclass(frozen=True)
class PedidoReserva:
    # None: a reserva e para o perfil de hospede do proprio usuario.
    hospede_id: uuid.UUID | None
    quarto_id: uuid.UUID
    check_in: date
    check_out: date
    adultos: int = 1
    criancas: int = 0
    bebes: int = 0
    berco: bool = False
    early_checkin: bool = False
    late_checkout: bool = False
    tipo_tarifa: str = TipoTarifa.REEMBOLSAVEL
    # Pares (servico_id, quantidade).
    servicos: tuple[tuple[uuid.UUID, int], ...] = ()


class ReservaService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = ReservaRepository(db)
        self.hospedes = HospedeRepository(db)
        self.quartos = QuartoRepository(db)
        self.temporadas = TemporadaRepository(db)
        self.servicos = ServicoAdicionalRepository(db)
        self.avaliacoes = AvaliacaoRepository(db)

    def solicitar(
        self,
        usuario_id: uuid.UUID,
        pedido: PedidoReserva,
        is_admin: bool = False,
        chave_idempotencia: str | None = None,
    ) -> Reserva:
        """Valida, calcula o preco e grava a reserva como pendente.

        A mensagem para a fila solicitacoes-reserva e gravada no outbox na
        mesma transacao; quem publica e o despachante, depois da resposta.
        """
        hospede = self._hospede_do_pedido(usuario_id, pedido.hospede_id, is_admin)

        # Repeticao da mesma requisicao (clique duplo, timeout): devolve a original.
        existente = self._repetida(hospede.id, chave_idempotencia)
        if existente is not None:
            return existente
        try:
            reserva = self._registrar_solicitacao(hospede, pedido, chave_idempotencia)
        except (RegraDeNegocioError, IntegrityError):
            self.db.rollback()
            # Outra requisicao com a mesma chave pode ter gravado no meio do caminho.
            existente = self._repetida(hospede.id, chave_idempotencia)
            if existente is not None:
                return existente
            raise
        return self.buscar(reserva.id)

    def _hospede_do_pedido(
        self, usuario_id: uuid.UUID, hospede_id: uuid.UUID | None, is_admin: bool
    ) -> Hospede:
        if hospede_id is None:
            # O administrador reserva em nome de alguem: precisa dizer de quem.
            if is_admin:
                raise DadosInvalidosError(
                    "Informe o perfil de hospede para realizar a reserva."
                )
            hospede = self.hospedes.get_by_usuario_id(usuario_id)
            if hospede is None:
                raise RecursoNaoEncontradoError(
                    "Perfil de hospede nao encontrado. "
                    "Cadastre seu perfil antes de reservar."
                )
            return hospede
        hospede = self.hospedes.get_by_id(hospede_id)
        if hospede is None or (not is_admin and hospede.usuario_id != usuario_id):
            raise RecursoNaoEncontradoError("Perfil de hospede nao encontrado.")
        return hospede

    def _repetida(
        self, hospede_id: uuid.UUID, chave_idempotencia: str | None
    ) -> Reserva | None:
        if not chave_idempotencia:
            return None
        return self.repository.get_by_chave_idempotencia(hospede_id, chave_idempotencia)

    def _registrar_solicitacao(
        self, hospede: Hospede, pedido: PedidoReserva, chave_idempotencia: str | None
    ) -> Reserva:
        quarto, diarias = self._validar_quarto_e_periodo(pedido)
        if self.repository.existe_solicitacao_ativa(
            hospede.id, quarto.id, pedido.check_in, pedido.check_out
        ):
            raise ConflitoDeDadosError(
                "Ja existe uma solicitacao sua para este quarto nesse periodo."
            )

        servicos = self._servicos_cobrados(pedido.servicos)
        orcamento = self._orcar(quarto, pedido, diarias, servicos)
        reserva = Reserva(
            hospede_id=hospede.id,
            quarto_id=quarto.id,
            check_in=pedido.check_in,
            check_out=pedido.check_out,
            adultos=pedido.adultos,
            criancas=pedido.criancas,
            bebes=pedido.bebes,
            hospedes_quantidade=pedido.adultos + pedido.criancas + pedido.bebes,
            berco=pedido.berco,
            early_checkin=pedido.early_checkin,
            late_checkout=pedido.late_checkout,
            tipo_tarifa=pedido.tipo_tarifa,
            status=StatusReserva.PENDENTE,
            valor_total=orcamento.total,
            detalhamento_preco=orcamento.detalhamento,
            chave_idempotencia=chave_idempotencia,
            servicos=[
                ReservaServico(
                    servico_id=servico.servico_id,
                    nome=servico.nome,
                    cobranca=servico.cobranca,
                    quantidade=servico.quantidade,
                    preco_unitario=servico.preco_unitario,
                    valor_total=total_do_servico(servico, diarias),
                )
                for servico in servicos
            ],
        )
        self.repository.adicionar(reserva)
        transicoes.registrar_criacao(self.db, reserva)
        # Gravada junto com a reserva: se o RabbitMQ cair, a mensagem nao se perde.
        OutboxRepository(self.db).adicionar(
            FILA_SOLICITACOES_RESERVA, {"reserva_id": str(reserva.id)}
        )
        self.db.commit()
        return reserva

    def cotar(self, pedido: PedidoReserva) -> Orcamento:
        quarto, diarias = self._validar_quarto_e_periodo(pedido)
        return self._orcar(quarto, pedido, diarias, self._servicos_cobrados(pedido.servicos))

    def _validar_quarto_e_periodo(self, pedido: PedidoReserva) -> tuple[Quarto, int]:
        diarias = validar_periodo(pedido.check_in, pedido.check_out)
        quarto = self.quartos.get_by_id(pedido.quarto_id)
        if quarto is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe quarto com id '{pedido.quarto_id}'."
            )
        self._validar_ocupacao(quarto, pedido)
        if self.repository.existe_conflito(quarto.id, pedido.check_in, pedido.check_out):
            raise QuartoIndisponivelError(
                "O quarto ja possui uma reserva ativa nesse periodo."
            )
        return quarto, diarias

    def _validar_ocupacao(self, quarto: Quarto, pedido: PedidoReserva) -> None:
        pessoas = pedido.adultos + pedido.criancas + pedido.bebes
        if pessoas > quarto.capacidade:
            raise QuartoIndisponivelError(
                f"O quarto comporta ate {quarto.capacidade} hospede(s), "
                "contando adultos, criancas e bebes."
            )
        if quarto.max_adultos is not None and pedido.adultos > quarto.max_adultos:
            raise QuartoIndisponivelError(f"O quarto comporta até {quarto.max_adultos} adulto(s).")
        if quarto.max_criancas is not None and pedido.criancas > quarto.max_criancas:
            raise QuartoIndisponivelError(f"O quarto comporta até {quarto.max_criancas} criança(s).")
        if pedido.berco and pedido.bebes == 0:
            raise DadosInvalidosError(
                "O berco so pode ser solicitado para reservas com bebe."
            )
        if pedido.tipo_tarifa not in TipoTarifa.TODOS:
            raise DadosInvalidosError(
                f"Tipo de tarifa invalido. Use um destes: {', '.join(TipoTarifa.TODOS)}."
            )

    def _servicos_cobrados(
        self, itens: tuple[tuple[uuid.UUID, int], ...]
    ) -> list[ServicoCobrado]:
        ids = [servico_id for servico_id, _ in itens]
        if len(ids) != len(set(ids)):
            raise DadosInvalidosError(
                "Cada servico adicional deve aparecer uma vez; use a quantidade."
            )
        catalogo = {servico.id: servico for servico in self.servicos.get_by_ids(ids)}
        cobrados = []
        for servico_id, quantidade in itens:
            servico = catalogo.get(servico_id)
            if servico is None or not servico.ativo:
                raise RecursoNaoEncontradoError(
                    f"Nao existe servico adicional ativo com id '{servico_id}'."
                )
            cobrados.append(
                ServicoCobrado(
                    servico_id=servico.id,
                    nome=servico.nome,
                    cobranca=servico.cobranca,
                    preco_unitario=Decimal(servico.preco),
                    quantidade=quantidade,
                )
            )
        return cobrados

    def _orcar(
        self,
        quarto: Quarto,
        pedido: PedidoReserva,
        diarias: int,
        servicos: list[ServicoCobrado],
    ) -> Orcamento:
        datas = [pedido.check_in + timedelta(days=dia) for dia in range(diarias)]
        temporadas = self.temporadas.listar_vigentes(quarto.hotel_id, datas[0], datas[-1])
        orcamento = calcular_orcamento(
            tarifa=TarifaQuarto(
                diaria=Decimal(quarto.preco_diaria),
                adultos_inclusos=quarto.adultos_inclusos,
                valor_adulto_extra=Decimal(quarto.valor_adulto_extra),
            ),
            adultos=pedido.adultos,
            criancas=pedido.criancas,
            bebes=pedido.bebes,
            noites=[
                (dia, multiplicador_do_dia(dia, quarto.hotel_id, temporadas))
                for dia in datas
            ],
            early_checkin=pedido.early_checkin,
            late_checkout=pedido.late_checkout,
            tipo_tarifa=pedido.tipo_tarifa,
            servicos=servicos,
        )
        if orcamento.total > VALOR_MAXIMO:
            raise DadosInvalidosError("O valor da reserva passa do limite permitido.")
        return orcamento

    def listar(
        self,
        hospede_id: uuid.UUID | None = None,
        quarto_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> list[Reserva]:
        if status is not None and status not in StatusReserva.TODOS:
            raise PeriodoInvalidoError(
                f"Status invalido. Use um destes: {', '.join(StatusReserva.TODOS)}."
            )
        return self.repository.listar(
            hospede_id=hospede_id, quarto_id=quarto_id, status=status
        )

    def buscar(self, reserva_id: uuid.UUID) -> Reserva:
        reserva = self.repository.get_by_id(reserva_id)
        if reserva is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe reserva com id '{reserva_id}'."
            )
        return reserva

    def buscar_do_usuario(
        self, reserva_id: uuid.UUID, usuario_id: uuid.UUID, is_admin: bool = False
    ) -> Reserva:
        """Reserva de outra pessoa responde como inexistente (404)."""
        reserva = self.repository.get_by_id(reserva_id)
        if reserva is None or (
            not is_admin and reserva.hospede.usuario_id != usuario_id
        ):
            raise RecursoNaoEncontradoError("Reserva nao encontrada.")
        return reserva

    def cancelar(self, reserva_id: uuid.UUID) -> Reserva:
        # Trava a linha: o cancelamento nao corre em paralelo com o worker.
        reserva = self.repository.get_para_atualizar(reserva_id)
        if reserva is None:
            raise RecursoNaoEncontradoError(
                f"Nao existe reserva com id '{reserva_id}'."
            )
        momento = relogio.agora()
        multa, reembolso = self._valores_do_cancelamento(reserva, momento)

        reserva.valor_multa = multa
        reserva.valor_reembolso = reembolso
        reserva.cancelada_em = momento
        transicoes.registrar_transicao(
            self.db,
            reserva,
            StatusReserva.CANCELADA,
            evento=EventoAuditoria.RESERVA_CANCELADA,
            detalhe=f"Multa de R$ {multa}; reembolso de R$ {reembolso}.",
            dados={
                "tipo_tarifa": reserva.tipo_tarifa,
                "multa": str(multa),
                "reembolso": str(reembolso),
            },
        )
        self.db.commit()
        return self.buscar(reserva_id)

    def _valores_do_cancelamento(
        self, reserva: Reserva, momento
    ) -> tuple[Decimal, Decimal]:
        """(multa, reembolso) de cancelar agora; erro se o status nao permite."""
        if reserva.status == StatusReserva.PROCESSANDO:
            raise TransicaoDeStatusInvalidaError(
                "O pagamento da reserva esta em processamento; tente novamente "
                "em instantes."
            )
        if reserva.status in StatusReserva.AGUARDANDO:
            # Ainda nao houve cobranca: nada a reter nem a devolver.
            return ZERO, ZERO
        if reserva.status != StatusReserva.CONFIRMADA:
            raise TransicaoDeStatusInvalidaError(
                f"Nao e possivel cancelar uma reserva com status {reserva.status}."
            )
        if momento >= inicio_da_estadia(reserva.check_in):
            raise TransicaoDeStatusInvalidaError(
                "Nao e possivel cancelar depois do horario de check-in."
            )
        resultado = calcular_cancelamento(
            tipo_tarifa=reserva.tipo_tarifa,
            valor_pago=reserva.valor_total,
            valor_uma_diaria=valor_primeira_noite(
                reserva.detalhamento_preco,
                reserva.valor_total,
                (reserva.check_out - reserva.check_in).days,
            ),
            check_in=reserva.check_in,
            momento=momento,
        )
        return resultado.multa, resultado.reembolso

    def previa_cancelamento(
        self, reserva_id: uuid.UUID, usuario_id: uuid.UUID, is_admin: bool = False
    ) -> dict:
        """Mostra multa e reembolso de cancelar agora, sem cancelar."""
        reserva = self.buscar_do_usuario(reserva_id, usuario_id, is_admin)
        previa = {
            "reserva_id": reserva.id,
            "tipo_tarifa": reserva.tipo_tarifa,
            "cancelamento_gratuito_ate": (
                prazo_cancelamento_gratuito(reserva.check_in)
                if reserva.tipo_tarifa == TipoTarifa.REEMBOLSAVEL
                else None
            ),
        }
        try:
            multa, reembolso = self._valores_do_cancelamento(reserva, relogio.agora())
        except TransicaoDeStatusInvalidaError as erro:
            return {
                **previa,
                "pode_cancelar": False,
                "motivo": str(erro),
                "valor_multa": ZERO,
                "valor_reembolso": ZERO,
            }
        return {
            **previa,
            "pode_cancelar": True,
            "valor_multa": multa,
            "valor_reembolso": reembolso,
        }

    def avaliar(
        self,
        reserva_id: uuid.UUID,
        usuario_id: uuid.UUID,
        nota: int,
        comentario: str | None,
    ) -> Avaliacao:
        # So o proprio hospede avalia; nem o administrador avalia por ele.
        reserva = self.buscar_do_usuario(reserva_id, usuario_id)
        if reserva.status not in (StatusReserva.CONFIRMADA, StatusReserva.CONCLUIDA):
            raise AvaliacaoNaoPermitidaError(
                "So e possivel avaliar reservas confirmadas."
            )
        if relogio.agora() < fim_da_estadia(reserva.check_out):
            raise AvaliacaoNaoPermitidaError(
                "A avaliacao fica disponivel depois do check-out."
            )
        if self.avaliacoes.get_by_reserva(reserva.id) is not None:
            raise ConflitoDeDadosError("Esta estadia ja foi avaliada.")
        try:
            return self.avaliacoes.create(
                reserva_id=reserva.id,
                hospede_id=reserva.hospede_id,
                nota=nota,
                comentario=comentario,
            )
        except IntegrityError as erro:
            self.db.rollback()
            raise ConflitoDeDadosError("Esta estadia ja foi avaliada.") from erro

    def buscar_avaliacao(
        self, reserva_id: uuid.UUID, usuario_id: uuid.UUID, is_admin: bool = False
    ) -> Avaliacao:
        reserva = self.buscar_do_usuario(reserva_id, usuario_id, is_admin)
        avaliacao = self.avaliacoes.get_by_reserva(reserva.id)
        if avaliacao is None:
            raise RecursoNaoEncontradoError("Esta estadia ainda nao foi avaliada.")
        return avaliacao
