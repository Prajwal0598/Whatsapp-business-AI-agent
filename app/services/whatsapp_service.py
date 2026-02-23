from typing import Any

import httpx

from app.core.config import Settings, get_settings


class WhatsAppServiceError(Exception):
    pass


class WhatsAppService:
    API_VERSION = "v18.0"

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    async def send_text_message(
        self,
        phone_number_id: str,
        to_number: str,
        text: str,
        context_message_id: str | None = None,
    ) -> dict[str, Any]:
        url = f"https://graph.facebook.com/{self.API_VERSION}/{phone_number_id}/messages"

        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_number,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": text,
            },
        }
        if context_message_id:
            payload["context"] = {"message_id": context_message_id}

        headers = {
            "Authorization": f"Bearer {self.settings.whatsapp_access_token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)

        if response.status_code >= 400:
            raise WhatsAppServiceError(
                f"WhatsApp send failed ({response.status_code}): {response.text}"
            )

        body = response.json()
        if "messages" not in body:
            raise WhatsAppServiceError(f"Unexpected WhatsApp response: {body}")
        return body
