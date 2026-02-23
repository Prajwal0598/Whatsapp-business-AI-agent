import hashlib
import hmac

import pytest

from app.core.webhook_security import WebhookSignatureError, verify_whatsapp_signature


def _build_signature(payload: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def test_verify_whatsapp_signature_accepts_valid_signature() -> None:
    payload = b'{"object":"whatsapp_business_account"}'
    secret = "super-secret"

    verify_whatsapp_signature(
        payload=payload,
        signature_header=_build_signature(payload, secret),
        app_secret=secret,
    )


def test_verify_whatsapp_signature_rejects_missing_signature() -> None:
    with pytest.raises(WebhookSignatureError, match="Missing"):
        verify_whatsapp_signature(
            payload=b"{}",
            signature_header=None,
            app_secret="super-secret",
        )


def test_verify_whatsapp_signature_rejects_invalid_signature() -> None:
    with pytest.raises(WebhookSignatureError, match="Invalid signature"):
        verify_whatsapp_signature(
            payload=b'{"object":"whatsapp_business_account"}',
            signature_header="sha256=deadbeef",
            app_secret="super-secret",
        )
