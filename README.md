# Clinic WhatsApp AI Agent SaaS Backend

## Setup

1. Create environment file:
```bash
cp .env.example .env
```

2. Update `.env` with real credentials.

3. Start with Docker:
```bash
docker compose up --build
```

4. Verify API health:
```bash
curl http://localhost:8000/health
```

## Database migrations

- Run migrations manually:
```bash
alembic upgrade head
```
- Docker startup already runs migrations before the API process starts.
- `AUTO_CREATE_TABLES` now defaults to `false`. Use migrations as the primary schema management flow.

## Webhook endpoint

- Verification + events: `GET/POST /webhooks/whatsapp`
- `POST /webhooks/whatsapp` requires a valid `X-Hub-Signature-256` header signed with `WHATSAPP_APP_SECRET`.

## Admin API

- Header required: `X-Admin-API-Key: <ADMIN_API_KEY>`
- Endpoints:
  - `GET /admin/patients`
  - `GET /admin/conversations/{patient_id}`
  - `GET /admin/appointment-requests`
