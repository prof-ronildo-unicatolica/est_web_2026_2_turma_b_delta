"""merge reservas (005) e busca do catalogo (a71c9e4b2f10)

Revision ID: 069593bbbbc8
Revises: ('005', 'a71c9e4b2f10')
Create Date: 2026-12-03

As duas linhas partiram da 004 em paralelo e nao mexem nas mesmas tabelas.
Juntar com um merge (em vez de mudar o down_revision de uma delas) funciona
tanto para banco que ja estava na 005 quanto para banco que ja estava na
a71c9e4b2f10.
"""

from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "069593bbbbc8"
down_revision: Union[str, Sequence[str], None] = (
    "005",
    "a71c9e4b2f10",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
