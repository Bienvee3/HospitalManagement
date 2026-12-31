"""Add the key of the form that created each record"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TABLES = ("doctors", "patients", "appointments")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("submission", sa.String(length=64), nullable=True))
        op.create_unique_constraint(op.f(f"uq_{table}_submission"), table, ["submission"])


def downgrade() -> None:
    for table in TABLES:
        op.drop_constraint(op.f(f"uq_{table}_submission"), table, type_="unique")
        op.drop_column(table, "submission")
