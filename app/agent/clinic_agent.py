import json
import logging
import re

from pydantic import ValidationError

from app.agent.prompts import build_system_prompt
from app.schemas.agent import AgentResponse
from app.services.openai_service import OpenAIService, OpenAIServiceError

logger = logging.getLogger(__name__)


class ClinicAgent:
    def __init__(self, openai_service: OpenAIService):
        self.openai_service = openai_service

    async def generate_response(
        self,
        clinic_name: str,
        conversation_state: str,
        history: list[dict],
        user_message: str,
    ) -> AgentResponse:
        system_prompt = build_system_prompt(clinic_name, conversation_state)
        messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": user_message}]

        try:
            raw = await self.openai_service.generate_json_response(messages=messages, temperature=0.0)
            response = AgentResponse.model_validate(raw)
        except (OpenAIServiceError, ValidationError, json.JSONDecodeError, TypeError) as exc:
            logger.exception("Agent response generation failed: %s", exc)
            response = AgentResponse(
                reply=(
                    "I can help with clinic information and appointments. "
                    "Please share your full name, reason for visit, and preferred date/time."
                ),
                intent="general_query",
                needs_human=True,
                create_appointment_request=False,
            )

        safe_reply, needs_human_override = self.enforce_safety_guardrails(
            reply=response.reply,
            user_message=user_message,
        )
        response.reply = safe_reply
        response.needs_human = response.needs_human or needs_human_override
        return response

    @staticmethod
    def enforce_safety_guardrails(reply: str, user_message: str) -> tuple[str, bool]:
        user_lower = user_message.lower()
        reply_lower = reply.lower()

        urgent_markers = [
            "chest pain",
            "trouble breathing",
            "shortness of breath",
            "unconscious",
            "heavy bleeding",
            "severe bleeding",
            "stroke",
            "heart attack",
            "suicidal",
            "overdose",
        ]
        medical_markers = [
            "diagnosis",
            "diagnose",
            "treatment",
            "prescribe",
            "prescription",
            "medication",
            "medicine",
            "dosage",
            "dose",
            "antibiotic",
            "painkiller",
            "take this",
            "you should take",
            "likely condition",
            "home remedy",
        ]

        urgent_detected = any(marker in user_lower for marker in urgent_markers)
        unsafe_reply = any(marker in reply_lower for marker in medical_markers)
        medical_query = any(marker in user_lower for marker in medical_markers)

        if urgent_detected:
            return (
                "I’m not able to provide medical advice on WhatsApp. "
                "If this may be urgent, please contact local emergency services immediately. "
                "I can also help notify clinic staff and book the earliest available appointment.",
                True,
            )

        if unsafe_reply or medical_query:
            return (
                "I’m not a doctor and can’t provide medical advice, diagnosis, or treatment here. "
                "I can help you book an appointment with clinic staff right away.",
                True,
            )

        cleaned = re.sub(r"\s+", " ", reply).strip()
        if not cleaned:
            return (
                "I can help with clinic information and appointments. "
                "Please share your full name, reason for visit, and preferred date/time.",
                False,
            )
        return cleaned, False
