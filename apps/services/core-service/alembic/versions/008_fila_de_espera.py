"""Adiciona inscrições e avisos de disponibilidade."""

import sqlalchemy as sa

from alembic import op

revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fila_espera",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "usuario_id",
            sa.Uuid(),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "quarto_id",
            sa.Uuid(),
            sa.ForeignKey("quartos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("check_in", sa.Date(), nullable=False),
        sa.Column("check_out", sa.Date(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notificado_em", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "usuario_id",
            "quarto_id",
            "check_in",
            "check_out",
            name="uq_fila_espera_usuario_quarto_periodo",
        ),
    )
    op.create_index(
        "ix_fila_espera_quarto_notificado",
        "fila_espera",
        ["quarto_id", "notificado_em"],
    )


def downgrade():
    op.drop_table("fila_espera")
