import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class MessageDirection(str, enum.Enum):
    incoming = "incoming"
    outgoing = "outgoing"


class MessageStatus(str, enum.Enum):
    received = "received"
    sent = "sent"
    delivered = "delivered"
    read = "read"
    failed = "failed"


class AppointmentStatus(str, enum.Enum):
    pending = "pending"
    contacted = "contacted"
    confirmed = "confirmed"
    cancelled = "cancelled"


class ConversationState(str, enum.Enum):
    START = "START"
    ASK_NAME = "ASK_NAME"
    ASK_REASON = "ASK_REASON"
    ASK_PREFERRED_DATE = "ASK_PREFERRED_DATE"
    COMPLETE = "COMPLETE"


class Clinic(Base):
    __tablename__ = "clinics"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    whatsapp_phone_number_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    whatsapp_business_account_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="whatsapp", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    patients: Mapped[list["Patient"]] = relationship(back_populates="clinic")
    messages: Mapped[list["Message"]] = relationship(back_populates="clinic")
    appointment_requests: Mapped[list["AppointmentRequest"]] = relationship(back_populates="clinic")


class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = (
        UniqueConstraint("clinic_id", "whatsapp_user_id", name="uq_patients_clinic_whatsapp_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    clinic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clinics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    whatsapp_user_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason_for_visit: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_appointment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    preferred_appointment_text: Mapped[str | None] = mapped_column(String(128), nullable=True)
    conversation_state: Mapped[ConversationState] = mapped_column(
        Enum(ConversationState, name="conversation_state"),
        default=ConversationState.START,
        nullable=False,
    )
    source: Mapped[str] = mapped_column(String(32), default="whatsapp", nullable=False)
    crm_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lead_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    clinic: Mapped[Clinic] = relationship(back_populates="patients")
    messages: Mapped[list["Message"]] = relationship(back_populates="patient")
    appointment_requests: Mapped[list["AppointmentRequest"]] = relationship(back_populates="patient")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    clinic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clinics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    direction: Mapped[MessageDirection] = mapped_column(Enum(MessageDirection, name="message_direction"), nullable=False)
    message_type: Mapped[str] = mapped_column(String(32), default="text", nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_message_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    whatsapp_message_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    in_reply_to_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[MessageStatus] = mapped_column(
        Enum(MessageStatus, name="message_status"),
        default=MessageStatus.received,
        nullable=False,
    )
    source: Mapped[str] = mapped_column(String(32), default="whatsapp", nullable=False)
    raw_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    clinic: Mapped[Clinic] = relationship(back_populates="messages")
    patient: Mapped[Patient | None] = relationship(back_populates="messages")


class AppointmentRequest(Base):
    __tablename__ = "appointment_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    clinic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clinics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    reason_for_visit: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_appointment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    preferred_appointment_text: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus, name="appointment_status"),
        default=AppointmentStatus.pending,
        nullable=False,
    )
    source: Mapped[str] = mapped_column(String(32), default="whatsapp", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    clinic: Mapped[Clinic] = relationship(back_populates="appointment_requests")
    patient: Mapped[Patient] = relationship(back_populates="appointment_requests")


Index("ix_patients_clinic_phone", Patient.clinic_id, Patient.phone_number)
Index("ix_patients_clinic_created", Patient.clinic_id, Patient.first_seen_at)
Index("ix_messages_clinic_created", Message.clinic_id, Message.created_at)
Index("ix_messages_clinic_patient_created", Message.clinic_id, Message.patient_id, Message.created_at)
Index("ix_appointments_clinic_status_created", AppointmentRequest.clinic_id, AppointmentRequest.status, AppointmentRequest.created_at)
