import hashlib
import hmac
import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_conversation_service
from app.api.routes.webhook import router
from app.core.config import get_settings


class DummyConversationService:
    async def process_webhook_payload(self, payload, session) -> None:
        return None


def _signature(payload: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _build_client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        webhook_verify_token="verify-token",
        webhook_app_secret="top-secret",
    )
    app.dependency_overrides[get_conversation_service] = lambda: DummyConversationService()
    return TestClient(app)


def test_verify_whatsapp_webhook_endpoint() -> None:
    with _build_client() as client:
        response = client.get(
            "/webhooks/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "verify-token",
                "hub.challenge": "12345",
            },
        )

    assert response.status_code == 200
    assert response.text == "12345"


def test_receive_webhook_requires_valid_signature() -> None:
    payload = {"object": "whatsapp_business_account", "entry": []}
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")

    with _build_client() as client:
        response = client.post(
            "/webhooks/whatsapp",
            data=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": "sha256=invalid",
            },
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid webhook signature"


def test_receive_webhook_accepts_valid_signature() -> None:
    payload = {"object": "whatsapp_business_account", "entry": []}
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")

    with _build_client() as client:
        response = client.post(
            "/webhooks/whatsapp",
            data=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _signature(body, "top-secret"),
            },
        )

    assert response.status_code == 200
    assert response.json() == {"status": "accepted"}
