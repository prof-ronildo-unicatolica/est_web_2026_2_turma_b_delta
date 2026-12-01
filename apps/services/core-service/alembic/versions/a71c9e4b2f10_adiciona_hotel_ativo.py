"""adiciona campo ativo aos hoteis

Revision ID: a71c9e4b2f10
Revises: c35a7df222d3
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a71c9e4b2f10"
down_revision: Union[str, None] = "c35a7df222d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "hoteis",
        sa.Column(
            "ativo",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )


def downgrade() -> None:
    op.drop_column("hoteis", "ativo")
