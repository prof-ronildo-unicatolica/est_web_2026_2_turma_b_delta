"""reservas: hospedes por faixa etaria, tarifas, temporadas, servicos, historico,
avaliacoes, outbox e bloqueio de sobreposicao no banco

Revision ID: 005
Revises: 004
Create Date: 2026-11-30

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "005"
down_revision: Union[str, Sequence[str], None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUS_VALIDOS = (
    "status IN ('pendente', 'em_fila', 'processando', 'confirmada', "
    "'recusada', 'cancelada', 'concluida')"
)


def upgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"

    # Quartos: adultos cobertos pela diaria e valor de cada adulto extra.
    op.add_column("quartos", sa.Column("adultos_inclusos", sa.Integer(), nullable=True))
    op.add_column(
        "quartos",
        sa.Column(
            "valor_adulto_extra",
            sa.Numeric(10, 2),
            nullable=False,
            server_default="0",
        ),
    )
    # Quartos ja cadastrados continuam cobrando so a diaria.
    op.execute("UPDATE quartos SET adultos_inclusos = capacidade")
    op.alter_column("quartos", "adultos_inclusos", nullable=False)
    op.create_check_constraint(
        "ck_quartos_adultos_inclusos_validos",
        "quartos",
        "adultos_inclusos BETWEEN 1 AND capacidade",
    )
    op.create_check_constraint(
        "ck_quartos_adulto_extra_nao_negativo", "quartos", "valor_adulto_extra >= 0"
    )

    op.create_table(
        "temporadas",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("nome", sa.String(length=60), nullable=False),
        sa.Column("hotel_id", sa.UUID(), nullable=True),
        sa.Column("data_inicio", sa.Date(), nullable=False),
        sa.Column("data_fim", sa.Date(), nullable=False),
        sa.Column("multiplicador", sa.Numeric(4, 2), nullable=False),
        sa.ForeignKeyConstraint(["hotel_id"], ["hoteis.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("data_fim >= data_inicio", name="ck_temporadas_periodo_valido"),
        sa.CheckConstraint(
            "multiplicador > 0", name="ck_temporadas_multiplicador_positivo"
        ),
    )
    op.create_index("ix_temporadas_hotel_id", "temporadas", ["hotel_id"])

    op.create_table(
        "servicos_adicionais",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("nome", sa.String(length=60), nullable=False),
        sa.Column("preco", sa.Numeric(10, 2), nullable=False),
        sa.Column("cobranca", sa.String(length=20), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nome"),
        sa.CheckConstraint(
            "preco >= 0", name="ck_servicos_adicionais_preco_nao_negativo"
        ),
        sa.CheckConstraint(
            "cobranca IN ('por_estadia', 'por_noite')",
            name="ck_servicos_adicionais_cobranca_valida",
        ),
    )

    # Reservas: hospedes por faixa etaria, opcoes, tarifa e dados do processamento.
    op.add_column("reservas", sa.Column("adultos", sa.Integer(), nullable=True))
    op.execute("UPDATE reservas SET adultos = hospedes_quantidade")
    op.alter_column("reservas", "adultos", nullable=False)
    for coluna in ("criancas", "bebes"):
        op.add_column(
            "reservas",
            sa.Column(coluna, sa.Integer(), nullable=False, server_default="0"),
        )
    for coluna in ("berco", "early_checkin", "late_checkout"):
        op.add_column(
            "reservas",
            sa.Column(coluna, sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    op.add_column(
        "reservas",
        sa.Column(
            "tipo_tarifa",
            sa.String(length=20),
            nullable=False,
            server_default="reembolsavel",
        ),
    )
    op.add_column("reservas", sa.Column("motivo_recusa", sa.String(40), nullable=True))
    op.add_column("reservas", sa.Column("detalhamento_preco", sa.JSON(), nullable=True))
    op.add_column(
        "reservas", sa.Column("chave_idempotencia", sa.String(64), nullable=True)
    )
    op.add_column(
        "reservas", sa.Column("pagamento_referencia", sa.String(64), nullable=True)
    )
    op.add_column("reservas", sa.Column("valor_multa", sa.Numeric(10, 2), nullable=True))
    op.add_column(
        "reservas", sa.Column("valor_reembolso", sa.Numeric(10, 2), nullable=True)
    )
    op.add_column(
        "reservas",
        sa.Column("cancelada_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "reservas",
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint("ck_reservas_adultos_positivo", "reservas", "adultos > 0")
    op.create_check_constraint(
        "ck_reservas_criancas_bebes_nao_negativos",
        "reservas",
        "criancas >= 0 AND bebes >= 0",
    )
    op.create_check_constraint(
        "ck_reservas_berco_exige_bebe", "reservas", "NOT berco OR bebes > 0"
    )
    op.create_check_constraint(
        "ck_reservas_tipo_tarifa_valido",
        "reservas",
        "tipo_tarifa IN ('reembolsavel', 'nao_reembolsavel')",
    )
    op.create_check_constraint("ck_reservas_status_valido", "reservas", STATUS_VALIDOS)
    op.create_unique_constraint(
        "uq_reservas_hospede_chave_idempotencia",
        "reservas",
        ["hospede_id", "chave_idempotencia"],
    )

    if postgres:
        # Garantia final contra overbooking: mesmo que duas transacoes passem
        # pela verificacao ao mesmo tempo, o banco recusa a segunda.
        op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        op.execute(
            """
            ALTER TABLE reservas
            ADD CONSTRAINT ex_reservas_quarto_sem_sobreposicao
            EXCLUDE USING gist (
                quarto_id WITH =,
                daterange(check_in, check_out, '[)') WITH &&
            )
            WHERE (status IN ('processando', 'confirmada'))
            """
        )

    op.create_table(
        "reserva_servicos",
        sa.Column("reserva_id", sa.UUID(), nullable=False),
        sa.Column("servico_id", sa.UUID(), nullable=False),
        sa.Column("nome", sa.String(length=60), nullable=False),
        sa.Column("cobranca", sa.String(length=20), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.Column("preco_unitario", sa.Numeric(10, 2), nullable=False),
        sa.Column("valor_total", sa.Numeric(10, 2), nullable=False),
        sa.ForeignKeyConstraint(["reserva_id"], ["reservas.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["servico_id"], ["servicos_adicionais.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("reserva_id", "servico_id"),
        sa.CheckConstraint(
            "quantidade > 0", name="ck_reserva_servicos_quantidade_positiva"
        ),
    )

    op.create_table(
        "historico_reservas",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reserva_id", sa.UUID(), nullable=False),
        sa.Column("status_anterior", sa.String(length=20), nullable=True),
        sa.Column("status_novo", sa.String(length=20), nullable=False),
        sa.Column("evento", sa.String(length=40), nullable=True),
        sa.Column("detalhe", sa.String(length=255), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reserva_id"], ["reservas.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_historico_reservas_reserva_id", "historico_reservas", ["reserva_id"]
    )

    op.create_table(
        "avaliacoes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("reserva_id", sa.UUID(), nullable=False),
        sa.Column("hospede_id", sa.UUID(), nullable=False),
        sa.Column("nota", sa.Integer(), nullable=False),
        sa.Column("comentario", sa.String(length=1000), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reserva_id"], ["reservas.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hospede_id"], ["hospedes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reserva_id", name="uq_avaliacoes_reserva"),
        sa.CheckConstraint("nota BETWEEN 1 AND 5", name="ck_avaliacoes_nota_1_a_5"),
    )
    op.create_index("ix_avaliacoes_hospede_id", "avaliacoes", ["hospede_id"])

    op.create_table(
        "mensagens_outbox",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mensagem_id", sa.UUID(), nullable=False),
        sa.Column("fila", sa.String(length=100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("publicada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tentativas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ultimo_erro", sa.String(length=500), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mensagem_id"),
    )
    op.create_index(
        "ix_mensagens_outbox_publicada_em", "mensagens_outbox", ["publicada_em"]
    )

    if postgres:
        # Reservas pendentes do fluxo antigo entram na fila para o worker decidir.
        op.execute(
            """
            INSERT INTO mensagens_outbox (mensagem_id, fila, payload, criada_em, tentativas)
            SELECT gen_random_uuid(), 'solicitacoes-reserva',
                   json_build_object('reserva_id', id::text), now(), 0
            FROM reservas
            WHERE status = 'pendente'
            """
        )


def downgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"

    op.drop_index("ix_mensagens_outbox_publicada_em", table_name="mensagens_outbox")
    op.drop_table("mensagens_outbox")
    op.drop_index("ix_avaliacoes_hospede_id", table_name="avaliacoes")
    op.drop_table("avaliacoes")
    op.drop_index("ix_historico_reservas_reserva_id", table_name="historico_reservas")
    op.drop_table("historico_reservas")
    op.drop_table("reserva_servicos")

    if postgres:
        op.execute(
            "ALTER TABLE reservas DROP CONSTRAINT IF EXISTS "
            "ex_reservas_quarto_sem_sobreposicao"
        )
    # Status que o modelo antigo nao conhece.
    op.execute(
        "UPDATE reservas SET status = 'pendente' "
        "WHERE status IN ('em_fila', 'processando')"
    )
    op.execute("UPDATE reservas SET status = 'cancelada' WHERE status = 'recusada'")
    op.drop_constraint(
        "uq_reservas_hospede_chave_idempotencia", "reservas", type_="unique"
    )
    for restricao in (
        "ck_reservas_status_valido",
        "ck_reservas_tipo_tarifa_valido",
        "ck_reservas_berco_exige_bebe",
        "ck_reservas_criancas_bebes_nao_negativos",
        "ck_reservas_adultos_positivo",
    ):
        op.drop_constraint(restricao, "reservas", type_="check")
    for coluna in (
        "atualizada_em",
        "cancelada_em",
        "valor_reembolso",
        "valor_multa",
        "pagamento_referencia",
        "chave_idempotencia",
        "detalhamento_preco",
        "motivo_recusa",
        "tipo_tarifa",
        "late_checkout",
        "early_checkin",
        "berco",
        "bebes",
        "criancas",
        "adultos",
    ):
        op.drop_column("reservas", coluna)

    op.drop_table("servicos_adicionais")
    op.drop_index("ix_temporadas_hotel_id", table_name="temporadas")
    op.drop_table("temporadas")

    op.drop_constraint("ck_quartos_adulto_extra_nao_negativo", "quartos", type_="check")
    op.drop_constraint("ck_quartos_adultos_inclusos_validos", "quartos", type_="check")
    op.drop_column("quartos", "valor_adulto_extra")
    op.drop_column("quartos", "adultos_inclusos")
