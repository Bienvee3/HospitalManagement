"""Create doctors and their weekly availability"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "doctors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=100), nullable=False),
        sa.Column("specialisation", sa.String(length=50), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doctors")),
        sa.UniqueConstraint("email", name=op.f("uq_doctors_email")),
    )
    op.create_table(
        "availability_windows",
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name=op.f("ck_availability_windows_weekday")),
        sa.CheckConstraint("starts_at < ends_at", name=op.f("ck_availability_windows_hours")),
        sa.ForeignKeyConstraint(
            ["doctor_id"], ["doctors.id"], name=op.f("fk_availability_windows_doctor_id_doctors")
        ),
        sa.PrimaryKeyConstraint("doctor_id", "weekday", name=op.f("pk_availability_windows")),
    )


def downgrade() -> None:
    op.drop_table("availability_windows")
    op.drop_table("doctors")
