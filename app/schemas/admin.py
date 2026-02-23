from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.entities import AppointmentStatus, ConversationState, MessageDirection, MessageStatus


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    clinic_id: UUID
    whatsapp_user_id: str
    full_name: str | None
    phone_number: str | None
    reason_for_visit: str | None
    preferred_appointment_at: datetime | None
    preferred_appointment_text: str | None
    conversation_state: ConversationState
    source: str
    crm_synced_at: datetime | None
    lead_completed_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    clinic_id: UUID
    patient_id: UUID | None
    direction: MessageDirection
    message_type: str
    content: str | None
    meta_message_id: str | None
    whatsapp_message_id: str | None
    status: MessageStatus
    source: str
    created_at: datetime


class AppointmentRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    clinic_id: UUID
    patient_id: UUID
    reason_for_visit: str | None
    preferred_appointment_at: datetime | None
    preferred_appointment_text: str | None
    status: AppointmentStatus
    source: str
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PatientsListResponse(BaseModel):
    items: list[PatientOut]
    limit: int
    offset: int
    count: int


class MessagesListResponse(BaseModel):
    items: list[MessageOut]
    limit: int
    offset: int
    count: int


class AppointmentRequestsListResponse(BaseModel):
    items: list[AppointmentRequestOut]
    limit: int
    offset: int
    count: int
