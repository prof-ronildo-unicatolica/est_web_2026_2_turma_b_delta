"""Fotos de hotéis e quartos (os arquivos ficam no MongoDB, no GridFS)."""

import sqlalchemy as sa

from alembic import op

revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fotos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "hotel_id",
            sa.Uuid(),
            sa.ForeignKey("hoteis.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "quarto_id",
            sa.Uuid(),
            sa.ForeignKey("quartos.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("largura", sa.Integer(), nullable=False),
        sa.Column("altura", sa.Integer(), nullable=False),
        sa.Column("arquivo_id", sa.String(length=64), nullable=False),
        sa.Column("miniatura_id", sa.String(length=64), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fotos_hotel_id", "fotos", ["hotel_id"])
    op.create_index("ix_fotos_quarto_id", "fotos", ["quarto_id"])


def downgrade():
    op.drop_table("fotos")
