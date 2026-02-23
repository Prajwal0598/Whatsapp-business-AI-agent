import hashlib
import hmac


class WebhookSignatureError(Exception):
    pass


def verify_whatsapp_signature(
    *,
    payload: bytes,
    signature_header: str | None,
    app_secret: str,
) -> None:
    if not signature_header:
        raise WebhookSignatureError("Missing X-Hub-Signature-256 header")

    algorithm, separator, provided_signature = signature_header.partition("=")
    if separator != "=" or algorithm.lower() != "sha256" or not provided_signature:
        raise WebhookSignatureError("Invalid signature header format")

    expected_signature = hmac.new(
        app_secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_signature, provided_signature):
        raise WebhookSignatureError("Invalid signature")
