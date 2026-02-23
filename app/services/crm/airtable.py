import asyncio
import urllib.parse

import httpx

from app.core.config import Settings, get_settings
from app.models.entities import Clinic, Patient
from app.services.crm.base import CRMProvider


class AirtableCRMProvider(CRMProvider):
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        if not self.settings.airtable_api_token or not self.settings.airtable_base_id:
            raise ValueError("Airtable configuration is required when CRM_PROVIDER=airtable")

    async def push_lead(self, clinic: Clinic, patient: Patient) -> None:
        base_url = (
            f"https://api.airtable.com/v0/{self.settings.airtable_base_id}/"
            f"{self.settings.airtable_table_name}"
        )
        headers = {
            "Authorization": f"Bearer {self.settings.airtable_api_token}",
            "Content-Type": "application/json",
        }

        phone = patient.phone_number or patient.whatsapp_user_id
        existing_id = await self._find_existing_record_id(
            base_url=base_url,
            headers=headers,
            clinic_phone_id=clinic.whatsapp_phone_number_id,
            phone=phone,
        )

        fields = {
            "Clinic": clinic.name,
            "ClinicPhoneNumberId": clinic.whatsapp_phone_number_id,
            "ClinicId": str(clinic.id),
            "PatientExternalId": str(patient.id),
            "FullName": patient.full_name or "",
            "PhoneNumber": phone,
            "WhatsAppUserId": patient.whatsapp_user_id,
            "ReasonForVisit": patient.reason_for_visit or "",
            "PreferredAppointment": patient.preferred_appointment_text
            or (patient.preferred_appointment_at.isoformat() if patient.preferred_appointment_at else ""),
        }

        if existing_id:
            payload = {"fields": fields}
            await self._request_with_retry(
                method="PATCH",
                url=f"{base_url}/{existing_id}",
                headers=headers,
                json=payload,
            )
            return

        payload = {"records": [{"fields": fields}]}
        await self._request_with_retry(
            method="POST",
            url=base_url,
            headers=headers,
            json=payload,
        )

    async def _find_existing_record_id(
        self,
        base_url: str,
        headers: dict[str, str],
        clinic_phone_id: str,
        phone: str,
    ) -> str | None:
        escaped_clinic = clinic_phone_id.replace("'", "\\'")
        escaped_phone = phone.replace("'", "\\'")
        formula = f"AND({{ClinicPhoneNumberId}}='{escaped_clinic}',{{PhoneNumber}}='{escaped_phone}')"
        query = urllib.parse.urlencode({"maxRecords": 1, "filterByFormula": formula})
        url = f"{base_url}?{query}"

        response = await self._request_with_retry(
            method="GET",
            url=url,
            headers=headers,
        )
        body = response.json()
        records = body.get("records", [])
        if not records:
            return None
        return records[0].get("id")

    async def _request_with_retry(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        json: dict | None = None,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(1, self.settings.crm_max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
                    response = await client.request(method=method, url=url, headers=headers, json=json)

                if response.status_code < 400:
                    return response

                if response.status_code not in {408, 409, 429, 500, 502, 503, 504}:
                    raise RuntimeError(
                        f"Airtable request failed ({response.status_code}): {response.text}"
                    )

                last_exc = RuntimeError(
                    f"Airtable retryable error ({response.status_code}): {response.text}"
                )
            except (httpx.HTTPError, RuntimeError) as exc:
                last_exc = exc

            if attempt < self.settings.crm_max_retries:
                await asyncio.sleep(self.settings.crm_retry_backoff_seconds * attempt)

        raise RuntimeError(f"Airtable request failed after retries: {last_exc}")
