import logging
import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse

from app.api.deps import get_conversation_service
from app.core.config import Settings, get_settings
from app.core.webhook_security import WebhookSignatureError, verify_whatsapp_signature
from app.db.session import SessionLocal
from app.services.conversation_service import ConversationService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.get("/whatsapp", response_class=PlainTextResponse)
async def verify_whatsapp_webhook(
    mode: str | None = Query(default=None, alias="hub.mode"),
    token: str | None = Query(default=None, alias="hub.verify_token"),
    challenge: str | None = Query(default=None, alias="hub.challenge"),
    settings: Settings = Depends(get_settings),
) -> str:
    if mode == "subscribe" and token == settings.webhook_verify_token and challenge is not None:
        return challenge

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Webhook verification failed")


async def _process_payload_in_background(
    payload: dict[str, Any],
    conversation_service: ConversationService,
) -> None:
    async with SessionLocal() as session:
        try:
            await conversation_service.process_webhook_payload(payload, session)
        except Exception as exc:
            logger.exception("Webhook processing failed: %s", exc)
            await session.rollback()


@router.post("/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
    conversation_service: ConversationService = Depends(get_conversation_service),
) -> dict[str, Any]:
    raw_body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")
    try:
        verify_whatsapp_signature(
            payload=raw_body,
            signature_header=signature,
            app_secret=settings.webhook_app_secret,
        )
    except WebhookSignatureError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook signature")

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload")

    if payload.get("object") != "whatsapp_business_account":
        return {"status": "ignored"}

    background_tasks.add_task(_process_payload_in_background, payload, conversation_service)
    return {"status": "accepted"}
