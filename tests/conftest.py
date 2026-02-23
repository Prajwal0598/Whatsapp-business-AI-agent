import os

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/clinic_agent_test")
os.environ.setdefault("WEBHOOK_VERIFY_TOKEN", "test-webhook-verify-token")
os.environ.setdefault("WHATSAPP_APP_SECRET", "test-whatsapp-app-secret")
os.environ.setdefault("WHATSAPP_ACCESS_TOKEN", "test-whatsapp-access-token")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-api-key")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-api-key")

from app.core.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def clear_settings_cache() -> None:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
