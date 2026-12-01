import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.relogio import FUSO_HOTEL
from app.services.precificacao import (
    ServicoCobrado,
    TarifaQuarto,
    calcular_cancelamento,
    calcular_orcamento,
    multiplicador_do_dia,
    total_do_servico,
    valor_primeira_noite,
)

D1 = date(2026, 12, 20)
D2 = D1 + timedelta(days=1)
D3 = D1 + timedelta(days=2)


def tarifa(diaria="150.00", inclusos=2, extra="60.00"):
    return TarifaQuarto(
        diaria=Decimal(diaria),
        adultos_inclusos=inclusos,
        valor_adulto_extra=Decimal(extra),
    )


def noites(*multiplicadores, inicio=D1):
    return [
        (inicio + timedelta(days=indice), Decimal(multiplicador))
        for indice, multiplicador in enumerate(multiplicadores)
    ]


def test_exemplo_completo_da_especificacao():
    # 3 adultos (2 inclusos), 1 crianca de 8 anos e 1 bebe; 2 noites de alta
    # temporada (x1,5); early check-in; tarifa nao reembolsavel.
    orcamento = calcular_orcamento(
        tarifa=tarifa(),
        adultos=3,
        criancas=1,
        bebes=1,
        noites=noites("1.5", "1.5"),
        early_checkin=True,
        tipo_tarifa="nao_reembolsavel",
    )
    detalhe = orcamento.detalhamento
    assert detalhe["noites"][0] == {
        "data": "2026-12-20",
        "multiplicador": "1.5",
        "diaria": "225.00",
        "adultos_extras": "90.00",
        "criancas": "45.00",
        "bebes": "0.00",
        "total": "360.00",
    }
    assert detalhe["subtotal_noites"] == "720.00"
    assert detalhe["taxa_early_checkin"] == "67.50"
    assert detalhe["subtotal_hospedagem"] == "787.50"
    assert detalhe["desconto_nao_reembolsavel"] == "78.75"
    assert orcamento.total == Decimal("708.75")


def test_sem_extras_cobra_apenas_a_diaria_por_noite():
    orcamento = calcular_orcamento(
        tarifa=tarifa(), adultos=2, criancas=0, bebes=0, noites=noites(1, 1, 1)
    )
    assert orcamento.total == Decimal("450.00")
    assert orcamento.detalhamento["adultos_extras"] == 0


def test_criancas_pagam_metade_da_tarifa_extra_e_bebes_nao_pagam():
    com_criancas = calcular_orcamento(
        tarifa=tarifa(), adultos=2, criancas=2, bebes=0, noites=noites(1)
    )
    com_bebes = calcular_orcamento(
        tarifa=tarifa(), adultos=2, criancas=2, bebes=3, noites=noites(1)
    )
    assert com_criancas.total == Decimal("210.00")  # 150 + 2 x 30
    assert com_bebes.total == com_criancas.total


def test_adultos_alem_dos_inclusos_pagam_a_tarifa_extra():
    orcamento = calcular_orcamento(
        tarifa=tarifa(inclusos=1), adultos=3, criancas=0, bebes=0, noites=noites(1)
    )
    assert orcamento.total == Decimal("270.00")  # 150 + 2 x 60
    assert orcamento.detalhamento["adultos_extras"] == 2


def test_multiplicador_e_aplicado_noite_a_noite():
    orcamento = calcular_orcamento(
        tarifa=tarifa(diaria="100.00"),
        adultos=1,
        criancas=0,
        bebes=0,
        noites=noites("1", "1.5"),
    )
    assert [noite["total"] for noite in orcamento.detalhamento["noites"]] == [
        "100.00",
        "150.00",
    ]
    assert orcamento.total == Decimal("250.00")


def test_early_e_late_custam_30_por_cento_da_diaria_da_primeira_e_da_ultima_noite():
    orcamento = calcular_orcamento(
        tarifa=tarifa(diaria="200.00"),
        adultos=1,
        criancas=0,
        bebes=0,
        noites=noites("1", "2"),
        early_checkin=True,
        late_checkout=True,
    )
    assert orcamento.detalhamento["taxa_early_checkin"] == "60.00"
    assert orcamento.detalhamento["taxa_late_checkout"] == "120.00"
    assert orcamento.total == Decimal("780.00")  # 200 + 400 + 60 + 120


def test_desconto_nao_reembolsavel_nao_incide_sobre_servicos():
    cafe = ServicoCobrado(uuid.uuid4(), "Cafe", "por_noite", Decimal("30.00"), 2)
    traslado = ServicoCobrado(uuid.uuid4(), "Traslado", "por_estadia", Decimal("50"), 1)
    orcamento = calcular_orcamento(
        tarifa=tarifa(diaria="100.00"),
        adultos=2,
        criancas=0,
        bebes=0,
        noites=noites(1, 1),
        tipo_tarifa="nao_reembolsavel",
        servicos=[cafe, traslado],
    )
    assert orcamento.detalhamento["desconto_nao_reembolsavel"] == "20.00"
    assert orcamento.detalhamento["subtotal_servicos"] == "170.00"
    assert orcamento.total == Decimal("350.00")  # 200 - 20 + 120 + 50


def test_valores_sao_arredondados_para_centavos_meio_para_cima():
    orcamento = calcular_orcamento(
        tarifa=tarifa(diaria="99.99", inclusos=1, extra="33.33"),
        adultos=1,
        criancas=1,
        bebes=0,
        noites=noites("1.15"),
    )
    noite = orcamento.detalhamento["noites"][0]
    assert noite["diaria"] == "114.99"  # 114.9885
    assert noite["criancas"] == "19.16"  # 16.665 x 1.15 = 19.16475
    assert orcamento.total == Decimal("134.15")


def test_orcamento_sem_noites_e_invalido():
    with pytest.raises(ValueError):
        calcular_orcamento(tarifa=tarifa(), adultos=1, criancas=0, bebes=0, noites=[])


def test_total_do_servico_por_noite_e_por_estadia():
    por_noite = ServicoCobrado(uuid.uuid4(), "Cafe", "por_noite", Decimal("25.00"), 2)
    por_estadia = ServicoCobrado(uuid.uuid4(), "Spa", "por_estadia", Decimal("80"), 1)
    assert total_do_servico(por_noite, 3) == Decimal("150.00")
    assert total_do_servico(por_estadia, 3) == Decimal("80.00")


def test_temporada_do_hotel_tem_prioridade_sobre_a_da_rede():
    hotel_id = uuid.uuid4()
    temporadas = [
        SimpleNamespace(
            hotel_id=None, data_inicio=D1, data_fim=D3, multiplicador=Decimal("1.20")
        ),
        SimpleNamespace(
            hotel_id=hotel_id, data_inicio=D2, data_fim=D2, multiplicador=Decimal("2")
        ),
        SimpleNamespace(
            hotel_id=uuid.uuid4(), data_inicio=D1, data_fim=D3, multiplicador=Decimal("3")
        ),
    ]
    assert multiplicador_do_dia(D1, hotel_id, temporadas) == Decimal("1.20")
    assert multiplicador_do_dia(D2, hotel_id, temporadas) == Decimal("2")
    assert multiplicador_do_dia(D3 + timedelta(days=1), hotel_id, temporadas) == 1


def instante_antes_do_check_in(check_in: date, horas: float) -> datetime:
    inicio = datetime.combine(check_in, datetime.min.time(), tzinfo=FUSO_HOTEL)
    return inicio + timedelta(hours=14) - timedelta(hours=horas)


def test_nao_reembolsavel_retem_100_por_cento():
    resultado = calcular_cancelamento(
        tipo_tarifa="nao_reembolsavel",
        valor_pago=Decimal("708.75"),
        valor_uma_diaria=Decimal("360.00"),
        check_in=D1,
        momento=instante_antes_do_check_in(D1, 24 * 30),
    )
    assert resultado.multa == Decimal("708.75")
    assert resultado.reembolso == Decimal("0.00")


def test_reembolsavel_e_gratis_ate_48h_antes_do_check_in():
    resultado = calcular_cancelamento(
        tipo_tarifa="reembolsavel",
        valor_pago=Decimal("450.00"),
        valor_uma_diaria=Decimal("150.00"),
        check_in=D1,
        momento=instante_antes_do_check_in(D1, 48),
    )
    assert resultado.multa == Decimal("0.00")
    assert resultado.reembolso == Decimal("450.00")


def test_reembolsavel_depois_do_prazo_paga_multa_de_uma_diaria():
    resultado = calcular_cancelamento(
        tipo_tarifa="reembolsavel",
        valor_pago=Decimal("450.00"),
        valor_uma_diaria=Decimal("150.00"),
        check_in=D1,
        momento=instante_antes_do_check_in(D1, 47),
    )
    assert resultado.multa == Decimal("150.00")
    assert resultado.reembolso == Decimal("300.00")


def test_multa_nunca_passa_do_valor_pago():
    resultado = calcular_cancelamento(
        tipo_tarifa="reembolsavel",
        valor_pago=Decimal("100.00"),
        valor_uma_diaria=Decimal("360.00"),
        check_in=D1,
        momento=instante_antes_do_check_in(D1, 1),
    )
    assert resultado.multa == Decimal("100.00")
    assert resultado.reembolso == Decimal("0.00")


def test_valor_da_primeira_noite_vem_do_detalhamento_ou_da_media():
    detalhamento = {"noites": [{"total": "360.00"}, {"total": "200.00"}]}
    assert valor_primeira_noite(detalhamento, Decimal("560.00"), 2) == Decimal("360.00")
    assert valor_primeira_noite(None, Decimal("450.00"), 3) == Decimal("150.00")
