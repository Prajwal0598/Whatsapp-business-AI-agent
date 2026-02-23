from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_admin_api_key
from app.db.session import get_session
from app.models.entities import AppointmentRequest, AppointmentStatus, ConversationState, Message, MessageStatus, Patient
from app.schemas.admin import (
    AppointmentRequestsListResponse,
    MessagesListResponse,
    PatientsListResponse,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(verify_admin_api_key)])


@router.get("/patients", response_model=PatientsListResponse)
async def list_patients(
    clinic_id: UUID = Query(...),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    conversation_state: ConversationState | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> PatientsListResponse:
    filters = [Patient.clinic_id == clinic_id]
    if from_date:
        filters.append(Patient.first_seen_at >= from_date)
    if to_date:
        filters.append(Patient.first_seen_at <= to_date)
    if conversation_state:
        filters.append(Patient.conversation_state == conversation_state)

    query = (
        select(Patient)
        .where(and_(*filters))
        .order_by(Patient.last_seen_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await session.execute(query)
    items = list(result.scalars().all())

    return PatientsListResponse(items=items, limit=limit, offset=offset, count=len(items))


@router.get("/conversations/{patient_id}", response_model=MessagesListResponse)
async def view_conversation(
    patient_id: UUID,
    clinic_id: UUID = Query(...),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    status_filter: MessageStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> MessagesListResponse:
    patient_result = await session.execute(
        select(Patient).where(Patient.id == patient_id, Patient.clinic_id == clinic_id)
    )
    patient = patient_result.scalar_one_or_none()
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    filters = [Message.patient_id == patient_id, Message.clinic_id == clinic_id]
    if from_date:
        filters.append(Message.created_at >= from_date)
    if to_date:
        filters.append(Message.created_at <= to_date)
    if status_filter:
        filters.append(Message.status == status_filter)

    query = (
        select(Message)
        .where(and_(*filters))
        .order_by(Message.created_at.asc())
        .limit(limit)
        .offset(offset)
    )
    result = await session.execute(query)
    items = list(result.scalars().all())

    return MessagesListResponse(items=items, limit=limit, offset=offset, count=len(items))


@router.get("/appointment-requests", response_model=AppointmentRequestsListResponse)
async def list_appointment_requests(
    clinic_id: UUID = Query(...),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    status_filter: AppointmentStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> AppointmentRequestsListResponse:
    filters = [AppointmentRequest.clinic_id == clinic_id]
    if from_date:
        filters.append(AppointmentRequest.created_at >= from_date)
    if to_date:
        filters.append(AppointmentRequest.created_at <= to_date)
    if status_filter:
        filters.append(AppointmentRequest.status == status_filter)

    query = (
        select(AppointmentRequest)
        .where(and_(*filters))
        .order_by(AppointmentRequest.created_at.desc())
        .limit(limit)
        .offset(offset)
    )

    result = await session.execute(query)
    items = list(result.scalars().all())

    return AppointmentRequestsListResponse(items=items, limit=limit, offset=offset, count=len(items))
