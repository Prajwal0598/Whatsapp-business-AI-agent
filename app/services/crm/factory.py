from app.core.config import Settings, get_settings
from app.services.crm.airtable import AirtableCRMProvider
from app.services.crm.base import CRMProvider, NoopCRMProvider


def get_crm_provider(settings: Settings | None = None) -> CRMProvider:
    cfg = settings or get_settings()
    if cfg.crm_provider == "airtable":
        return AirtableCRMProvider(cfg)
    return NoopCRMProvider()
