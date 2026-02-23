from pydantic import BaseModel, Field


class CollectedData(BaseModel):
    full_name: str | None = None
    phone_number: str | None = None
    reason_for_visit: str | None = None
    preferred_datetime: str | None = None


class AgentResponse(BaseModel):
    reply: str = Field(min_length=1)
    intent: str = Field(default="general_query")
    needs_human: bool = False
    create_appointment_request: bool = False
    collected_data: CollectedData = Field(default_factory=CollectedData)
