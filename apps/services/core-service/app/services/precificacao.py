"""Regras de preco e de cancelamento das reservas.

Funcoes puras (sem banco). O servico de reservas monta os dados, chama
`calcular_orcamento` e grava o resultado na reserva: o valor final e sempre
o calculado no servidor, nunca o enviado pelo cliente.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.core.relogio import FUSO_HOTEL
from app.models.reserva import CobrancaServico, TipoTarifa

CENTAVO = Decimal("0.01")
ZERO = Decimal("0.00")
# Faixas etarias: bebe ate 5 anos (nao paga), crianca de 6 a 12 anos (paga
# metade da tarifa extra de adulto); a partir de 13 anos conta como adulto.
IDADE_MAXIMA_BEBE = 5
IDADE_MAXIMA_CRIANCA = 12
PERCENTUAL_CRIANCA = Decimal("0.50")
PERCENTUAL_EARLY_LATE = Decimal("0.30")
DESCONTO_NAO_REEMBOLSAVEL = Decimal("0.10")
HORA_CHECKIN = time(14, 0)
HORA_CHECKOUT = time(12, 0)
PRAZO_CANCELAMENTO_GRATUITO = timedelta(hours=48)


def arredondar(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class TarifaQuarto:
    diaria: Decimal
    adultos_inclusos: int
    valor_adulto_extra: Decimal


@dataclass(frozen=True)
class ServicoCobrado:
    servico_id: uuid.UUID
    nome: str
    cobranca: str
    preco_unitario: Decimal
    quantidade: int


@dataclass(frozen=True)
class Orcamento:
    total: Decimal
    detalhamento: dict


@dataclass(frozen=True)
class ResultadoCancelamento:
    multa: Decimal
    reembolso: Decimal


def temporada_do_dia(dia: date, hotel_id, temporadas: Iterable):
    """A temporada do proprio hotel vence a da rede; None fora de temporada."""
    vigentes = [t for t in temporadas if t.data_inicio <= dia <= t.data_fim]
    do_hotel = [t for t in vigentes if t.hotel_id == hotel_id]
    da_rede = [t for t in vigentes if t.hotel_id is None]
    escolhidas = do_hotel or da_rede
    return escolhidas[0] if escolhidas else None


def multiplicador_do_dia(dia: date, hotel_id, temporadas: Iterable) -> Decimal:
    """Fora de temporada o multiplicador vale 1."""
    temporada = temporada_do_dia(dia, hotel_id, temporadas)
    return Decimal(temporada.multiplicador) if temporada else Decimal("1")


def total_do_servico(servico: ServicoCobrado, quantidade_noites: int) -> Decimal:
    vezes = quantidade_noites if servico.cobranca == CobrancaServico.POR_NOITE else 1
    return arredondar(servico.preco_unitario * servico.quantidade * vezes)


def calcular_orcamento(
    *,
    tarifa: TarifaQuarto,
    adultos: int,
    criancas: int,
    bebes: int,
    noites: list[tuple[date, Decimal]],
    early_checkin: bool = False,
    late_checkout: bool = False,
    tipo_tarifa: str = TipoTarifa.REEMBOLSAVEL,
    servicos: Iterable[ServicoCobrado] = (),
) -> Orcamento:
    """Calcula o total noite a noite.

    `noites` traz cada data da estadia com o multiplicador de temporada dela.
    O multiplicador vale para a diaria e para os extras de pessoas daquela
    noite. Early check-in e late check-out custam 30% da diaria do quarto
    (ja com temporada) da primeira e da ultima noite. O desconto da tarifa
    nao reembolsavel vale sobre a hospedagem; servicos adicionais ficam fora.
    """
    if not noites:
        raise ValueError("A reserva precisa de pelo menos uma noite.")

    adultos_extras = max(0, adultos - tarifa.adultos_inclusos)
    valor_crianca = tarifa.valor_adulto_extra * PERCENTUAL_CRIANCA

    linhas = []
    for dia, multiplicador in noites:
        diaria = arredondar(tarifa.diaria * multiplicador)
        extras = arredondar(adultos_extras * tarifa.valor_adulto_extra * multiplicador)
        valor_criancas = arredondar(criancas * valor_crianca * multiplicador)
        linhas.append(
            {
                "data": dia.isoformat(),
                "multiplicador": str(multiplicador),
                "diaria": diaria,
                "adultos_extras": extras,
                "criancas": valor_criancas,
                "bebes": ZERO,
                "total": diaria + extras + valor_criancas,
            }
        )

    subtotal_noites = sum((linha["total"] for linha in linhas), ZERO)
    taxa_early = (
        arredondar(linhas[0]["diaria"] * PERCENTUAL_EARLY_LATE) if early_checkin else ZERO
    )
    taxa_late = (
        arredondar(linhas[-1]["diaria"] * PERCENTUAL_EARLY_LATE)
        if late_checkout
        else ZERO
    )
    hospedagem = subtotal_noites + taxa_early + taxa_late
    desconto = (
        arredondar(hospedagem * DESCONTO_NAO_REEMBOLSAVEL)
        if tipo_tarifa == TipoTarifa.NAO_REEMBOLSAVEL
        else ZERO
    )

    itens_servico = []
    for servico in servicos:
        itens_servico.append(
            {
                "servico_id": str(servico.servico_id),
                "nome": servico.nome,
                "cobranca": servico.cobranca,
                "quantidade": servico.quantidade,
                "preco_unitario": str(servico.preco_unitario),
                "total": str(total_do_servico(servico, len(linhas))),
            }
        )
    subtotal_servicos = sum(
        (Decimal(item["total"]) for item in itens_servico), ZERO
    )
    total = hospedagem - desconto + subtotal_servicos

    detalhamento = {
        "adultos": adultos,
        "adultos_inclusos": tarifa.adultos_inclusos,
        "adultos_extras": adultos_extras,
        "criancas": criancas,
        "bebes": bebes,
        "noites": [
            {chave: str(valor) for chave, valor in linha.items()} for linha in linhas
        ],
        "subtotal_noites": str(subtotal_noites),
        "taxa_early_checkin": str(taxa_early),
        "taxa_late_checkout": str(taxa_late),
        "subtotal_hospedagem": str(hospedagem),
        "desconto_nao_reembolsavel": str(desconto),
        "servicos": itens_servico,
        "subtotal_servicos": str(subtotal_servicos),
        "total": str(total),
    }
    return Orcamento(total=total, detalhamento=detalhamento)


def inicio_da_estadia(check_in: date) -> datetime:
    return datetime.combine(check_in, HORA_CHECKIN, tzinfo=FUSO_HOTEL)


def prazo_cancelamento_gratuito(check_in: date) -> datetime:
    return inicio_da_estadia(check_in) - PRAZO_CANCELAMENTO_GRATUITO


def fim_da_estadia(check_out: date) -> datetime:
    return datetime.combine(check_out, HORA_CHECKOUT, tzinfo=FUSO_HOTEL)


def valor_primeira_noite(
    detalhamento: dict | None, valor_total: Decimal, diarias: int
) -> Decimal:
    """Valor de uma diaria para a multa: a primeira noite como foi cobrada."""
    if detalhamento and detalhamento.get("noites"):
        return Decimal(detalhamento["noites"][0]["total"])
    # Reservas anteriores ao detalhamento: media por noite do valor cobrado.
    return arredondar(Decimal(valor_total) / diarias)


def calcular_cancelamento(
    *,
    tipo_tarifa: str,
    valor_pago: Decimal,
    valor_uma_diaria: Decimal,
    check_in: date,
    momento: datetime,
) -> ResultadoCancelamento:
    """Reembolsavel: gratis ate 48h antes do check-in, depois multa de uma diaria.
    Nao reembolsavel: retem 100%."""
    valor_pago = Decimal(valor_pago)
    if tipo_tarifa == TipoTarifa.NAO_REEMBOLSAVEL:
        return ResultadoCancelamento(multa=valor_pago, reembolso=ZERO)
    if momento <= prazo_cancelamento_gratuito(check_in):
        return ResultadoCancelamento(multa=ZERO, reembolso=valor_pago)
    multa = min(Decimal(valor_uma_diaria), valor_pago)
    return ResultadoCancelamento(multa=multa, reembolso=valor_pago - multa)
