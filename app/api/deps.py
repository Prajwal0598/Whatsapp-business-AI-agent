from functools import lru_cache

from app.agent.clinic_agent import ClinicAgent
from app.services.conversation_service import ConversationService
from app.services.crm.factory import get_crm_provider
from app.services.openai_service import OpenAIService
from app.services.whatsapp_service import WhatsAppService


@lru_cache(maxsize=1)
def get_openai_service() -> OpenAIService:
    return OpenAIService()


@lru_cache(maxsize=1)
def get_whatsapp_service() -> WhatsAppService:
    return WhatsAppService()


@lru_cache(maxsize=1)
def get_clinic_agent() -> ClinicAgent:
    return ClinicAgent(openai_service=get_openai_service())


@lru_cache(maxsize=1)
def get_conversation_service() -> ConversationService:
    return ConversationService(
        clinic_agent=get_clinic_agent(),
        whatsapp_service=get_whatsapp_service(),
        crm_provider=get_crm_provider(),
    )
