import logging
import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.clinic_agent import ClinicAgent
from app.core.config import Settings, get_settings
from app.models.entities import (
    AppointmentRequest,
    Clinic,
    ConversationState,
    Message,
    MessageDirection,
    MessageStatus,
    Patient,
)
from app.schemas.agent import AgentResponse, CollectedData
from app.services.crm.base import CRMProvider
from app.services.whatsapp_service import WhatsAppService, WhatsAppServiceError

logger = logging.getLogger(__name__)


class ConversationService:
    def __init__(
        self,
        clinic_agent: ClinicAgent,
        whatsapp_service: WhatsAppService,
        crm_provider: CRMProvider,
        settings: Settings | None = None,
    ):
        self.clinic_agent = clinic_agent
        self.whatsapp_service = whatsapp_service
        self.crm_provider = crm_provider
        self.settings = settings or get_settings()

    async def process_webhook_payload(self, payload: dict[str, Any], session: AsyncSession) -> None:
        if payload.get("object") != "whatsapp_business_account":
            return

        for entry in payload.get("entry", []):
            business_account_id = entry.get("id")
            for change in entry.get("changes", []):
                value = change.get("value", {})

                statuses = value.get("statuses") or []
                if statuses:
                    logger.info("Ignoring non-message webhook event statuses_count=%s", len(statuses))

                messages = value.get("messages") or []
                if not messages:
                    continue

                for message_event in messages:
                    # Ignore non-message payloads and non-text messages for this clinic workflow.
                    if message_event.get("type") != "text":
                        continue
                    try:
                        await self._process_single_incoming_text(
                            value=value,
                            message_event=message_event,
                            business_account_id=business_account_id,
                            session=session,
                        )
                    except Exception as exc:
                        logger.exception("Failed to process incoming WhatsApp message: %s", exc)
                        await session.rollback()

    async def _process_single_incoming_text(
        self,
        value: dict[str, Any],
        message_event: dict[str, Any],
        business_account_id: str | None,
        session: AsyncSession,
    ) -> None:
        metadata = value.get("metadata", {})
        phone_number_id = metadata.get("phone_number_id")
        if not phone_number_id:
            return

        incoming_message_id = message_event.get("id")
        user_id = message_event.get("from")
        user_text = (message_event.get("text") or {}).get("body", "").strip()
        if not incoming_message_id or not user_id or not user_text:
            return

        contacts = value.get("contacts", [])
        contact_profile_name = None
        if contacts:
            contact_profile_name = contacts[0].get("profile", {}).get("name")

        logger.info(
            "Incoming WhatsApp text received phone_number_id=%s from=%s meta_message_id=%s",
            phone_number_id,
            user_id,
            incoming_message_id,
        )

        async with session.begin():
            duplicate_check = await session.execute(
                select(Message).where(
                    (Message.meta_message_id == incoming_message_id)
                    | (Message.whatsapp_message_id == incoming_message_id)
                )
            )
            if duplicate_check.scalar_one_or_none() is not None:
                logger.info("Skipping duplicate incoming message meta_message_id=%s", incoming_message_id)
                return

            clinic = await self._get_or_create_clinic(
                session=session,
                phone_number_id=phone_number_id,
                business_account_id=business_account_id,
            )
            patient = await self._get_or_create_patient(
                session=session,
                clinic=clinic,
                whatsapp_user_id=user_id,
                contact_name=contact_profile_name,
            )

            history = await self._load_history(session=session, patient_id=patient.id)

            incoming_message = Message(
                clinic_id=clinic.id,
                patient_id=patient.id,
                direction=MessageDirection.incoming,
                message_type="text",
                content=user_text,
                meta_message_id=incoming_message_id,
                whatsapp_message_id=incoming_message_id,
                status=MessageStatus.received,
                source="whatsapp",
                raw_payload=message_event,
            )
            session.add(incoming_message)
            agent_response = await self._handle_stateful_conversation(
                clinic=clinic,
                patient=patient,
                user_message=user_text,
                history=history,
            )

            logger.info(
                "AI response generated clinic_id=%s patient_id=%s state=%s intent=%s",
                clinic.id,
                patient.id,
                patient.conversation_state.value,
                agent_response.intent,
            )

            outgoing_message_id, outgoing_status = await self._send_and_record_reply(
                clinic=clinic,
                patient=patient,
                reply_text=agent_response.reply,
                incoming_message_id=incoming_message_id,
            )

            outgoing_message = Message(
                clinic_id=clinic.id,
                patient_id=patient.id,
                direction=MessageDirection.outgoing,
                message_type="text",
                content=agent_response.reply,
                meta_message_id=outgoing_message_id,
                whatsapp_message_id=outgoing_message_id,
                in_reply_to_message_id=incoming_message_id,
                status=outgoing_status,
                source="whatsapp",
                raw_payload={
                    "intent": agent_response.intent,
                    "needs_human": agent_response.needs_human,
                    "conversation_state": patient.conversation_state.value,
                },
            )
            session.add(outgoing_message)

            await self._create_appointment_if_needed(session=session, clinic=clinic, patient=patient)

            # CRM failures are logged and swallowed by design so replies are never blocked.
            await self._push_lead_if_ready(clinic=clinic, patient=patient)

    async def _handle_stateful_conversation(
        self,
        clinic: Clinic,
        patient: Patient,
        user_message: str,
        history: list[dict[str, str]],
    ) -> AgentResponse:
        patient.phone_number = self._extract_phone_number(user_message) or patient.phone_number or patient.whatsapp_user_id

        current_state = self._normalize_state(patient)

        if self._is_urgent_medical_case(user_message):
            reply = (
                "I can’t provide medical advice on WhatsApp. "
                "If this may be urgent, please contact local emergency services immediately. "
                "I can notify clinic staff and help arrange the earliest available appointment."
            )
            patient.conversation_state = current_state
            patient.last_seen_at = datetime.now(timezone.utc)
            return AgentResponse(
                reply=reply,
                intent="medical_advice",
                needs_human=True,
                create_appointment_request=False,
                collected_data=self._patient_collected_data(patient),
            )

        if self._is_medical_advice_request(user_message):
            reply = (
                "I’m not a doctor and can’t provide medical advice, diagnosis, or treatment here. "
                "I can help you book an appointment with clinic staff."
            )
            follow_up = self._state_follow_up_prompt(current_state)
            patient.last_seen_at = datetime.now(timezone.utc)
            return AgentResponse(
                reply=f"{reply} {follow_up}".strip(),
                intent="medical_advice",
                needs_human=True,
                create_appointment_request=False,
                collected_data=self._patient_collected_data(patient),
            )

        info_intent = self._detect_info_intent(user_message)

        if current_state == ConversationState.START:
            next_state = self._next_required_state(patient)
            patient.conversation_state = next_state
            current_state = next_state

        if current_state == ConversationState.ASK_NAME:
            extracted_name = self._extract_name(user_message)
            if extracted_name:
                patient.full_name = extracted_name
                patient.conversation_state = ConversationState.ASK_REASON
                patient.last_seen_at = datetime.now(timezone.utc)
                return AgentResponse(
                    reply=(
                        f"Thanks, {extracted_name}. Could you share the reason for your visit?"
                    ),
                    intent="appointment",
                    needs_human=False,
                    create_appointment_request=False,
                    collected_data=self._patient_collected_data(patient),
                )

            if info_intent:
                info = await self.clinic_agent.generate_response(
                    clinic_name=clinic.name,
                    conversation_state=current_state.value,
                    history=history,
                    user_message=user_message,
                )
                return AgentResponse(
                    reply=f"{info.reply} To continue booking, please share your full name.",
                    intent=info.intent,
                    needs_human=info.needs_human,
                    create_appointment_request=False,
                    collected_data=self._patient_collected_data(patient),
                )

            patient.last_seen_at = datetime.now(timezone.utc)
            return AgentResponse(
                reply="To book your appointment, please share your full name.",
                intent="appointment",
                needs_human=False,
                create_appointment_request=False,
                collected_data=self._patient_collected_data(patient),
            )

        if current_state == ConversationState.ASK_REASON:
            if info_intent:
                info = await self.clinic_agent.generate_response(
                    clinic_name=clinic.name,
                    conversation_state=current_state.value,
                    history=history,
                    user_message=user_message,
                )
                return AgentResponse(
                    reply=f"{info.reply} To continue booking, please share your reason for visit.",
                    intent=info.intent,
                    needs_human=info.needs_human,
                    create_appointment_request=False,
                    collected_data=self._patient_collected_data(patient),
                )

            reason = self._extract_reason(user_message)
            if not reason:
                return AgentResponse(
                    reply="Please share a short reason for your visit so we can continue your booking.",
                    intent="appointment",
                    needs_human=False,
                    create_appointment_request=False,
                    collected_data=self._patient_collected_data(patient),
                )

            patient.reason_for_visit = reason
            patient.conversation_state = ConversationState.ASK_PREFERRED_DATE
            patient.last_seen_at = datetime.now(timezone.utc)
            return AgentResponse(
                reply="Thanks. What is your preferred appointment date and time?",
                intent="appointment",
                needs_human=False,
                create_appointment_request=False,
                collected_data=self._patient_collected_data(patient),
            )

        if current_state == ConversationState.ASK_PREFERRED_DATE:
            if info_intent and not self._looks_like_date_or_time(user_message):
                info = await self.clinic_agent.generate_response(
                    clinic_name=clinic.name,
                    conversation_state=current_state.value,
                    history=history,
                    user_message=user_message,
                )
                return AgentResponse(
                    reply=(
                        f"{info.reply} To complete booking, please share your preferred appointment date and time."
                    ),
                    intent=info.intent,
                    needs_human=info.needs_human,
                    create_appointment_request=False,
                    collected_data=self._patient_collected_data(patient),
                )

            preferred = user_message.strip()
            if not self._looks_like_date_or_time(preferred):
                return AgentResponse(
                    reply="Please share your preferred appointment date and time (for example: 2026-02-25 10:30 AM).",
                    intent="appointment",
                    needs_human=False,
                    create_appointment_request=False,
                    collected_data=self._patient_collected_data(patient),
                )

            patient.preferred_appointment_text = preferred
            parsed = self._parse_datetime(preferred)
            if parsed is not None:
                patient.preferred_appointment_at = parsed

            patient.conversation_state = ConversationState.COMPLETE
            patient.lead_completed_at = datetime.now(timezone.utc)
            patient.last_seen_at = datetime.now(timezone.utc)

            return AgentResponse(
                reply=(
                    "Perfect, your request is captured. "
                    "Our clinic team will contact you shortly to confirm the appointment."
                ),
                intent="appointment",
                needs_human=False,
                create_appointment_request=True,
                collected_data=self._patient_collected_data(patient),
            )

        if current_state == ConversationState.COMPLETE:
            if self._is_reschedule_request(user_message):
                patient.conversation_state = ConversationState.ASK_PREFERRED_DATE
                patient.last_seen_at = datetime.now(timezone.utc)
                return AgentResponse(
                    reply="Sure, please share your new preferred appointment date and time.",
                    intent="appointment",
                    needs_human=False,
                    create_appointment_request=False,
                    collected_data=self._patient_collected_data(patient),
                )

            info = await self.clinic_agent.generate_response(
                clinic_name=clinic.name,
                conversation_state=current_state.value,
                history=history,
                user_message=user_message,
            )
            patient.last_seen_at = datetime.now(timezone.utc)
            return AgentResponse(
                reply=info.reply,
                intent=info.intent,
                needs_human=info.needs_human,
                create_appointment_request=False,
                collected_data=self._patient_collected_data(patient),
            )

        patient.last_seen_at = datetime.now(timezone.utc)
        patient.conversation_state = ConversationState.ASK_NAME
        return AgentResponse(
            reply="To get started, please share your full name.",
            intent="appointment",
            needs_human=False,
            create_appointment_request=False,
            collected_data=self._patient_collected_data(patient),
        )

    async def _get_or_create_clinic(
        self,
        session: AsyncSession,
        phone_number_id: str,
        business_account_id: str | None,
    ) -> Clinic:
        query: Select[tuple[Clinic]] = select(Clinic).where(Clinic.whatsapp_phone_number_id == phone_number_id)
        result = await session.execute(query)
        clinic = result.scalar_one_or_none()
        if clinic:
            if business_account_id and not clinic.whatsapp_business_account_id:
                clinic.whatsapp_business_account_id = business_account_id
            return clinic

        clinic = Clinic(
            name=self.settings.default_clinic_name,
            whatsapp_phone_number_id=phone_number_id,
            whatsapp_business_account_id=business_account_id,
            source="whatsapp",
        )
        session.add(clinic)
        await session.flush()
        return clinic

    async def _get_or_create_patient(
        self,
        session: AsyncSession,
        clinic: Clinic,
        whatsapp_user_id: str,
        contact_name: str | None,
    ) -> Patient:
        query = select(Patient).where(
            Patient.clinic_id == clinic.id,
            Patient.whatsapp_user_id == whatsapp_user_id,
        )
        result = await session.execute(query)
        patient = result.scalar_one_or_none()
        if patient:
            patient.last_seen_at = datetime.now(timezone.utc)
            if contact_name and not patient.full_name:
                patient.full_name = contact_name
            if not patient.phone_number:
                patient.phone_number = whatsapp_user_id
            return patient

        patient = Patient(
            clinic_id=clinic.id,
            whatsapp_user_id=whatsapp_user_id,
            full_name=contact_name,
            phone_number=whatsapp_user_id,
            conversation_state=ConversationState.START,
            source="whatsapp",
        )
        session.add(patient)
        await session.flush()
        return patient

    async def _load_history(self, session: AsyncSession, patient_id: Any) -> list[dict[str, str]]:
        query = (
            select(Message)
            .where(Message.patient_id == patient_id, Message.message_type == "text", Message.content.isnot(None))
            .order_by(Message.created_at.desc())
            .limit(self.settings.agent_context_window)
        )
        result = await session.execute(query)
        rows = list(result.scalars().all())
        rows.reverse()

        history: list[dict[str, str]] = []
        for row in rows:
            role = "user" if row.direction == MessageDirection.incoming else "assistant"
            if row.content:
                history.append({"role": role, "content": row.content})
        return history

    async def _create_appointment_if_needed(
        self,
        session: AsyncSession,
        clinic: Clinic,
        patient: Patient,
    ) -> None:
        if patient.conversation_state != ConversationState.COMPLETE:
            return

        ready = bool(
            patient.full_name
            and patient.phone_number
            and patient.reason_for_visit
            and (patient.preferred_appointment_text or patient.preferred_appointment_at)
        )
        if not ready:
            return

        existing = await session.execute(
            select(AppointmentRequest)
            .where(
                and_(
                    AppointmentRequest.patient_id == patient.id,
                    AppointmentRequest.reason_for_visit == patient.reason_for_visit,
                    AppointmentRequest.preferred_appointment_text == patient.preferred_appointment_text,
                )
            )
            .order_by(AppointmentRequest.created_at.desc())
            .limit(1)
        )
        if existing.scalar_one_or_none():
            return

        appointment = AppointmentRequest(
            clinic_id=clinic.id,
            patient_id=patient.id,
            reason_for_visit=patient.reason_for_visit,
            preferred_appointment_at=patient.preferred_appointment_at,
            preferred_appointment_text=patient.preferred_appointment_text,
            source="whatsapp",
            notes="Created by AI assistant from WhatsApp conversation.",
        )
        session.add(appointment)

    async def _push_lead_if_ready(self, clinic: Clinic, patient: Patient) -> None:
        if patient.crm_synced_at is not None:
            return

        details_ready = bool(
            patient.full_name
            and patient.phone_number
            and patient.reason_for_visit
            and (patient.preferred_appointment_at or patient.preferred_appointment_text)
        )
        if not details_ready:
            return

        try:
            await self.crm_provider.push_lead(clinic, patient)
            patient.crm_synced_at = datetime.now(timezone.utc)
        except Exception as exc:
            logger.exception(
                "Failed to sync lead to CRM clinic_id=%s patient_id=%s error=%s",
                clinic.id,
                patient.id,
                exc,
            )

    async def _send_and_record_reply(
        self,
        clinic: Clinic,
        patient: Patient,
        reply_text: str,
        incoming_message_id: str,
    ) -> tuple[str | None, MessageStatus]:
        try:
            api_response = await self.whatsapp_service.send_text_message(
                phone_number_id=clinic.whatsapp_phone_number_id,
                to_number=patient.whatsapp_user_id,
                text=reply_text,
                context_message_id=incoming_message_id,
            )
            messages = api_response.get("messages", [])
            message_id = messages[0].get("id") if messages else None
            return message_id, MessageStatus.sent
        except WhatsAppServiceError as exc:
            logger.exception(
                "Failed to send WhatsApp reply clinic_id=%s patient_id=%s error=%s",
                clinic.id,
                patient.id,
                exc,
            )
            return None, MessageStatus.failed

    def _normalize_state(self, patient: Patient) -> ConversationState:
        if patient.conversation_state == ConversationState.COMPLETE:
            return ConversationState.COMPLETE
        next_state = self._next_required_state(patient)
        patient.conversation_state = next_state
        return next_state

    @staticmethod
    def _next_required_state(patient: Patient) -> ConversationState:
        if not patient.full_name:
            return ConversationState.ASK_NAME
        if not patient.reason_for_visit:
            return ConversationState.ASK_REASON
        if not patient.preferred_appointment_text and not patient.preferred_appointment_at:
            return ConversationState.ASK_PREFERRED_DATE
        return ConversationState.COMPLETE

    @staticmethod
    def _extract_name(message: str) -> str | None:
        cleaned = message.strip()
        patterns = [
            r"^(?:my name is|i am|i'm|this is)\s+([a-zA-Z][a-zA-Z\s'.-]{1,70})$",
            r"^name\s*[:\-]\s*([a-zA-Z][a-zA-Z\s'.-]{1,70})$",
        ]
        for pattern in patterns:
            match = re.match(pattern, cleaned, flags=re.IGNORECASE)
            if match:
                return match.group(1).strip().title()

        if len(cleaned.split()) in {2, 3} and re.fullmatch(r"[a-zA-Z\s'.-]+", cleaned):
            return cleaned.title()
        return None

    @staticmethod
    def _extract_reason(message: str) -> str | None:
        cleaned = message.strip()
        if len(cleaned) < 3:
            return None
        return cleaned[:500]

    @staticmethod
    def _extract_phone_number(message: str) -> str | None:
        digits = re.sub(r"\D", "", message)
        if len(digits) < 10 or len(digits) > 15:
            return None
        return digits

    @staticmethod
    def _looks_like_date_or_time(message: str) -> bool:
        value = message.lower()
        date_markers = [
            "am",
            "pm",
            "today",
            "tomorrow",
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
            "jan",
            "feb",
            "mar",
            "apr",
            "may",
            "jun",
            "jul",
            "aug",
            "sep",
            "oct",
            "nov",
            "dec",
            "/",
            "-",
            ":",
        ]
        has_digit = any(ch.isdigit() for ch in value)
        has_marker = any(marker in value for marker in date_markers)
        return has_digit and has_marker

    @staticmethod
    def _is_reschedule_request(message: str) -> bool:
        text = message.lower()
        return any(token in text for token in ["reschedule", "change", "move", "another time", "new time"])

    @staticmethod
    def _is_medical_advice_request(message: str) -> bool:
        text = message.lower()
        markers = [
            "diagnosis",
            "diagnose",
            "treat",
            "treatment",
            "medicine",
            "medication",
            "drug",
            "dosage",
            "dose",
            "prescribe",
            "what should i take",
            "what medicine",
            "is this serious",
            "what is wrong with me",
        ]
        return any(marker in text for marker in markers)

    @staticmethod
    def _is_urgent_medical_case(message: str) -> bool:
        text = message.lower()
        urgent_markers = [
            "chest pain",
            "trouble breathing",
            "shortness of breath",
            "faint",
            "unconscious",
            "heavy bleeding",
            "severe bleeding",
            "stroke",
            "heart attack",
            "overdose",
            "suicidal",
            "emergency",
        ]
        return any(marker in text for marker in urgent_markers)

    @staticmethod
    def _detect_info_intent(message: str) -> str | None:
        text = message.lower()
        rules = {
            "services": ["service", "procedure", "offer", "treatments available"],
            "timings": ["hours", "timing", "open", "close", "working time"],
            "location": ["location", "address", "where", "map", "directions"],
            "pricing": ["price", "cost", "fee", "charges", "pricing"],
            "greeting": ["hello", "hi", "hey", "good morning", "good evening"],
        }
        for intent, tokens in rules.items():
            if any(token in text for token in tokens):
                return intent
        return None

    @staticmethod
    def _state_follow_up_prompt(state: ConversationState) -> str:
        prompts = {
            ConversationState.ASK_NAME: "Please share your full name to continue.",
            ConversationState.ASK_REASON: "Please share the reason for your visit to continue.",
            ConversationState.ASK_PREFERRED_DATE: "Please share your preferred appointment date and time.",
            ConversationState.COMPLETE: "Your request is recorded, and our team will contact you shortly.",
            ConversationState.START: "Please share your full name to begin booking.",
        }
        return prompts[state]

    @staticmethod
    def _patient_collected_data(patient: Patient) -> CollectedData:
        return CollectedData(
            full_name=patient.full_name,
            phone_number=patient.phone_number,
            reason_for_visit=patient.reason_for_visit,
            preferred_datetime=patient.preferred_appointment_text,
        )

    @staticmethod
    def _parse_datetime(value: str) -> datetime | None:
        raw = value.strip()
        for candidate in [raw, raw.replace("Z", "+00:00"), raw.replace(" ", "T")]:
            try:
                parsed = datetime.fromisoformat(candidate)
                if parsed.tzinfo is None:
                    return parsed.replace(tzinfo=timezone.utc)
                return parsed
            except ValueError:
                continue
        return None
