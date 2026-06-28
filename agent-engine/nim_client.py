from __future__ import annotations

import json
import os
import time
from copy import deepcopy
from typing import Any

from orchestrator.logging_config import get_logger
from orchestrator.models import LLMClientError
from orchestrator.rate_limiter import TokenBucketRateLimiter


TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}

logger = get_logger("nim_client")


class NimClient:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://integrate.api.nvidia.com/v1",
        rate_limiter: TokenBucketRateLimiter | None = None,
        max_attempts: int = 3,
    ):
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY")
        self.base_url = base_url
        self.rate_limiter = rate_limiter or TokenBucketRateLimiter.for_requests_per_minute(40)
        self.max_attempts = max_attempts
        self._client = None

    def chat_tool_call(self, model: str, messages: list[dict], tool_schema: dict) -> dict[str, Any]:
        if not self.api_key:
            raise LLMClientError("NVIDIA_API_KEY is required for live NIM calls")
        self.rate_limiter.acquire()
        client = self._openai_client()
        request_messages = deepcopy(messages)
        last_error = None
        schema_repair_used = False
        attempt = 0
        while attempt < self.max_attempts:
            try:
                logger.info("NIM request: model=%s, attempt=%d/%d", model, attempt + 1, self.max_attempts)
                response = client.chat.completions.create(
                    model=model,
                    messages=request_messages,
                    tools=[{"type": "function", "function": tool_schema}],
                    tool_choice={"type": "function", "function": {"name": tool_schema["name"]}},
                )
                result = self._parse_tool_result(response, tool_schema)
                logger.info("NIM response received successfully for model=%s", model)
                return result
            except _SchemaRepairableError as exc:
                last_error = exc
                if schema_repair_used:
                    break
                schema_repair_used = True
                request_messages = self._with_schema_repair_message(request_messages, tool_schema, str(exc))
                logger.warning("NIM schema validation failed for model=%s; retrying once with repair prompt: %s", model, exc)
                continue
            except Exception as exc:
                last_error = exc
                status_code = getattr(exc, "status_code", None)
                if status_code not in TRANSIENT_STATUS_CODES or attempt == self.max_attempts - 1:
                    break
                wait = 2 ** attempt
                logger.warning("NIM transient error (status=%s), retrying in %ds", status_code, wait)
                time.sleep(wait)
                attempt += 1
                continue
            attempt += 1
        raise LLMClientError(f"NIM request failed after {self.max_attempts} attempts: {last_error}")

    def _parse_tool_result(self, response: Any, tool_schema: dict) -> dict[str, Any]:
        tool_calls = response.choices[0].message.tool_calls or []
        if not tool_calls:
            raise _SchemaRepairableError("Model response did not include a tool call")
        raw_arguments = tool_calls[0].function.arguments
        try:
            result = json.loads(raw_arguments)
        except json.JSONDecodeError as exc:
            raise _SchemaRepairableError(f"Tool arguments were not valid JSON: {exc}") from exc
        self._validate_required_fields(result, tool_schema)
        return result

    def _validate_required_fields(self, result: dict[str, Any], tool_schema: dict) -> None:
        if not isinstance(result, dict):
            raise _SchemaRepairableError("Tool arguments must decode to a JSON object")
        required = tool_schema.get("parameters", {}).get("required", [])
        missing = [field for field in required if field not in result]
        if missing:
            raise _SchemaRepairableError(f"Tool arguments missing required fields: {missing}")

    def _with_schema_repair_message(self, messages: list[dict], tool_schema: dict, error: str) -> list[dict]:
        required = tool_schema.get("parameters", {}).get("required", [])
        return [
            *messages,
            {
                "role": "user",
                "content": (
                    "Your previous response did not match the required tool schema. "
                    f"Error: {error}. Call the `{tool_schema['name']}` tool again with valid JSON "
                    f"arguments and include all required fields: {required}."
                ),
            },
        ]

    def _openai_client(self):
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise LLMClientError("Install the openai package to use live NIM calls") from exc
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client


class _SchemaRepairableError(Exception):
    """Raised for malformed tool output that should get one correction prompt."""
