"""catalogo: categoria e localizacao de hoteis, uf/limite de cidades e comodidades

Revision ID: 004
Revises: 8c1f3e2d4a90
Create Date: 2026-11-29

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "004"
down_revision: Union[str, Sequence[str], None] = "8c1f3e2d4a90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Cidades: UF e limite territorial (GeoJSON).
    op.add_column("cidades", sa.Column("uf", sa.String(length=2), nullable=True))
    op.add_column("cidades", sa.Column("limite_geojson", sa.JSON(), nullable=True))

    # Hoteis: categoria (estrelas), endereco, coordenadas e descricao.
    # Colunas opcionais para nao quebrar hoteis ja cadastrados.
    op.add_column("hoteis", sa.Column("estrelas", sa.Integer(), nullable=True))
    op.add_column("hoteis", sa.Column("endereco", sa.String(length=200), nullable=True))
    op.add_column("hoteis", sa.Column("latitude", sa.Numeric(9, 6), nullable=True))
    op.add_column("hoteis", sa.Column("longitude", sa.Numeric(9, 6), nullable=True))
    op.add_column("hoteis", sa.Column("descricao", sa.Text(), nullable=True))
    op.create_index("ix_hoteis_estrelas", "hoteis", ["estrelas"])
    op.create_check_constraint(
        "ck_hoteis_estrelas_1_a_5",
        "hoteis",
        "estrelas IS NULL OR (estrelas BETWEEN 1 AND 5)",
    )
    op.create_check_constraint(
        "ck_hoteis_latitude_valida",
        "hoteis",
        "latitude IS NULL OR (latitude BETWEEN -90 AND 90)",
    )
    op.create_check_constraint(
        "ck_hoteis_longitude_valida",
        "hoteis",
        "longitude IS NULL OR (longitude BETWEEN -180 AND 180)",
    )

    # Comodidades e associacao N:N com hoteis.
    op.create_table(
        "comodidades",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("nome", sa.String(length=60), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nome", name="uq_comodidades_nome"),
    )
    op.create_table(
        "hotel_comodidades",
        sa.Column("hotel_id", sa.UUID(), nullable=False),
        sa.Column("comodidade_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["hotel_id"], ["hoteis.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["comodidade_id"], ["comodidades.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("hotel_id", "comodidade_id"),
    )


def downgrade() -> None:
    op.drop_table("hotel_comodidades")
    op.drop_table("comodidades")

    op.drop_constraint("ck_hoteis_longitude_valida", "hoteis", type_="check")
    op.drop_constraint("ck_hoteis_latitude_valida", "hoteis", type_="check")
    op.drop_constraint("ck_hoteis_estrelas_1_a_5", "hoteis", type_="check")
    op.drop_index("ix_hoteis_estrelas", table_name="hoteis")
    op.drop_column("hoteis", "descricao")
    op.drop_column("hoteis", "longitude")
    op.drop_column("hoteis", "latitude")
    op.drop_column("hoteis", "endereco")
    op.drop_column("hoteis", "estrelas")

    op.drop_column("cidades", "limite_geojson")
    op.drop_column("cidades", "uf")
