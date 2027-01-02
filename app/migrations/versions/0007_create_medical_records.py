"""Create medical records, and give a doctor a login account"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("doctors", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_unique_constraint(op.f("uq_doctors_user_id"), "doctors", ["user_id"])
    op.create_foreign_key(op.f("fk_doctors_user_id_users"), "doctors", "users", ["user_id"], ["id"])
    op.create_table(
        "medical_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.Column("diagnosis", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=op.f("fk_medical_records_appointment_id_appointments"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_medical_records_author_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_medical_records")),
        sa.UniqueConstraint("appointment_id", name=op.f("uq_medical_records_appointment_id")),
    )


def downgrade() -> None:
    op.drop_table("medical_records")
    op.drop_constraint(op.f("fk_doctors_user_id_users"), "doctors", type_="foreignkey")
    op.drop_constraint(op.f("uq_doctors_user_id"), "doctors", type_="unique")
    op.drop_column("doctors", "user_id")
