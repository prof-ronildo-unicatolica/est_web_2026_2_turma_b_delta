"""Acrescenta limites opcionais de adultos e crianças por quarto."""

from alembic import op
import sqlalchemy as sa

revision = "006"
down_revision = "069593bbbbc8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("quartos", sa.Column("max_adultos", sa.Integer(), nullable=True))
    op.add_column("quartos", sa.Column("max_criancas", sa.Integer(), nullable=True))
    op.create_check_constraint("ck_quartos_max_adultos", "quartos", "max_adultos BETWEEN 1 AND capacidade")
    op.create_check_constraint("ck_quartos_max_criancas", "quartos", "max_criancas BETWEEN 0 AND capacidade")


def downgrade() -> None:
    op.drop_constraint("ck_quartos_max_criancas", "quartos", type_="check")
    op.drop_constraint("ck_quartos_max_adultos", "quartos", type_="check")
    op.drop_column("quartos", "max_criancas")
    op.drop_column("quartos", "max_adultos")
