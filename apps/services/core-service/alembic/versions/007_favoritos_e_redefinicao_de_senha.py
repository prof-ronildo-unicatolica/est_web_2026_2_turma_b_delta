"""favoritos dos hospedes e tokens de redefinicao de senha

Revision ID: 007
Revises: 006
Create Date: 2026-12-04

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "007"
down_revision: Union[str, Sequence[str], None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "favoritos",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("usuario_id", sa.UUID(), nullable=False),
        sa.Column("hotel_id", sa.UUID(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hoteis.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "usuario_id", "hotel_id", name="uq_favoritos_usuario_hotel"
        ),
    )
    op.create_index("ix_favoritos_hotel_id", "favoritos", ["hotel_id"])

    op.create_table(
        "tokens_redefinicao_senha",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("usuario_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usado_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "token_hash", name="uq_tokens_redefinicao_senha_token_hash"
        ),
    )
    op.create_index(
        "ix_tokens_redefinicao_senha_usuario_id",
        "tokens_redefinicao_senha",
        ["usuario_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_tokens_redefinicao_senha_usuario_id",
        table_name="tokens_redefinicao_senha",
    )
    op.drop_table("tokens_redefinicao_senha")
    op.drop_index("ix_favoritos_hotel_id", table_name="favoritos")
    op.drop_table("favoritos")
