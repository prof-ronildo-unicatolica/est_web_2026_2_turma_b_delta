"""Registra os avisos por e-mail já enviados (evita e-mail repetido)."""

import sqlalchemy as sa

from alembic import op

revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notificacoes_enviadas",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("evento_id", sa.Uuid(), nullable=False),
        sa.Column("tipo", sa.String(length=40), nullable=False),
        sa.Column("destinatario", sa.String(length=100), nullable=False),
        sa.Column("assunto", sa.String(length=200), nullable=False),
        sa.Column("enviado_em", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("evento_id", name="uq_notificacoes_enviadas_evento_id"),
    )


def downgrade():
    op.drop_table("notificacoes_enviadas")
