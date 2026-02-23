import json
from typing import Any

from openai import APIConnectionError, APIError, APITimeoutError, AsyncOpenAI, RateLimitError

from app.core.config import Settings, get_settings


class OpenAIServiceError(Exception):
    pass


class OpenAIService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.client = AsyncOpenAI(
            api_key=self.settings.openai_api_key,
            timeout=self.settings.openai_timeout_seconds,
        )

    async def generate_json_response(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        try:
            completion = await self.client.chat.completions.create(
                model=self.settings.openai_model,
                messages=messages,
                temperature=temperature,
                response_format={"type": "json_object"},
            )
        except (APIConnectionError, APITimeoutError, RateLimitError, APIError) as exc:
            raise OpenAIServiceError(str(exc)) from exc

        content = completion.choices[0].message.content
        if not content:
            raise OpenAIServiceError("Empty response from OpenAI")

        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise OpenAIServiceError("Invalid JSON response from OpenAI") from exc
