from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    MetaData,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Role(StrEnum):
    RECEPTIONIST = "receptionist"
    DOCTOR = "doctor"
    ADMINISTRATOR = "administrator"


class AppointmentStatus(StrEnum):
    SCHEDULED = "Scheduled"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"


class Base(DeclarativeBase):
    # Fixed names let a later migration refer to a constraint.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Submitted:
    """A record created with a form. The key stops the same form from creating another one."""

    submission: Mapped[str | None] = mapped_column(String(64), unique=True)


class User(Submitted, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(60))
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            name="role",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda roles: [role.value for role in roles],
        )
    )
    is_active: Mapped[bool] = mapped_column(default=True)


class UserSession(Base):
    __tablename__ = "user_sessions"

    # SHA-256 of the cookie value, so a leaked table contains no usable session.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class Doctor(Submitted, Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100))
    specialisation: Mapped[str] = mapped_column(String(50))
    phone: Mapped[str] = mapped_column(String(16))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    # The account with which the doctor logs in. An account belongs to one doctor at most.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)

    account: Mapped[User | None] = relationship()
    availability: Mapped[list["AvailabilityWindow"]] = relationship(
        order_by="AvailabilityWindow.weekday"
    )


class AvailabilityWindow(Base):
    """The hours a doctor works on one day of the week. No row means a day off."""

    __tablename__ = "availability_windows"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday"),
        CheckConstraint("starts_at < ends_at", name="hours"),
    )

    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), primary_key=True)
    weekday: Mapped[int] = mapped_column(SmallInteger, primary_key=True)  # Monday is 0
    starts_at: Mapped[time]
    ends_at: Mapped[time]


class Patient(Submitted, Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100))
    date_of_birth: Mapped[date]
    # Optional: a newborn or a foreign visitor may not have one.
    national_id: Mapped[str | None] = mapped_column(String(20), unique=True)
    phone: Mapped[str] = mapped_column(String(16))
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str] = mapped_column(String(200))


class Appointment(Submitted, Base):
    """One slot of a doctor's calendar. A cancelled appointment frees its slot."""

    __tablename__ = "appointments"
    __table_args__ = (
        # The no-double-booking rule. It also holds when two people book at the same moment.
        Index(
            "uq_appointments_doctor_id_starts_at",
            "doctor_id",
            "starts_at",
            unique=True,
            postgresql_where=text("status <> 'Cancelled'"),
        ),
        # Slots start on the hour or half hour, so equal starts are the only possible clash.
        CheckConstraint("mod(extract(epoch FROM starts_at), 1800) = 0", name="slot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(200))
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(
            AppointmentStatus,
            name="status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda statuses: [status.value for status in statuses],
        ),
        default=AppointmentStatus.SCHEDULED,
    )

    patient: Mapped[Patient] = relationship()
    doctor: Mapped[Doctor] = relationship()


class MedicalRecord(Base):
    """What happened in one consultation. It is never changed or deleted."""

    __tablename__ = "medical_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointments.id"), unique=True)
    # The account that wrote it, even if the doctor uses another one later.
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    visit_date: Mapped[date]
    diagnosis: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    appointment: Mapped[Appointment] = relationship()
