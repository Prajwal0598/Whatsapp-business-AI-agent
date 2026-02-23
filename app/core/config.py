from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="Clinic WhatsApp AI Agent", alias="APP_NAME")
    environment: str = Field(default="production", alias="ENVIRONMENT")

    database_url: str = Field(alias="DATABASE_URL")
    auto_create_tables: bool = Field(default=False, alias="AUTO_CREATE_TABLES")

    webhook_verify_token: str = Field(alias="WEBHOOK_VERIFY_TOKEN")
    webhook_app_secret: str = Field(alias="WHATSAPP_APP_SECRET")
    whatsapp_access_token: str = Field(alias="WHATSAPP_ACCESS_TOKEN")
    whatsapp_api_version: str = Field(default="v18.0", alias="WHATSAPP_API_VERSION")

    openai_api_key: str = Field(alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o", alias="OPENAI_MODEL")
    openai_timeout_seconds: int = Field(default=30, alias="OPENAI_TIMEOUT_SECONDS")
    agent_context_window: int = Field(default=12, alias="AGENT_CONTEXT_WINDOW")

    admin_api_key: str = Field(alias="ADMIN_API_KEY")

    crm_provider: Literal["none", "airtable"] = Field(default="none", alias="CRM_PROVIDER")
    airtable_api_token: str | None = Field(default=None, alias="AIRTABLE_API_TOKEN")
    airtable_base_id: str | None = Field(default=None, alias="AIRTABLE_BASE_ID")
    airtable_table_name: str = Field(default="Leads", alias="AIRTABLE_TABLE_NAME")
    crm_max_retries: int = Field(default=3, alias="CRM_MAX_RETRIES")
    crm_retry_backoff_seconds: float = Field(default=0.5, alias="CRM_RETRY_BACKOFF_SECONDS")

    default_clinic_name: str = Field(default="Default Clinic", alias="DEFAULT_CLINIC_NAME")
    http_timeout_seconds: int = Field(default=20, alias="HTTP_TIMEOUT_SECONDS")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
