"""Remember the form that created an account, so sending it twice creates one"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("submission", sa.String(length=64), nullable=True))
    op.create_unique_constraint(op.f("uq_users_submission"), "users", ["submission"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_users_submission"), "users", type_="unique")
    op.drop_column("users", "submission")
