from types import SimpleNamespace

from nim_client import NimClient


class NoopLimiter:
    def acquire(self):
        pass


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


class FakeClient:
    def __init__(self, responses):
        self.chat = SimpleNamespace(completions=FakeCompletions(responses))


def tool_response(arguments):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    tool_calls=[
                        SimpleNamespace(function=SimpleNamespace(arguments=arguments))
                    ]
                )
            )
        ]
    )


def test_nim_client_repairs_malformed_tool_arguments_once():
    client = NimClient(api_key="test-key", rate_limiter=NoopLimiter(), max_attempts=1)
    fake = FakeClient([
        tool_response("{bad json"),
        tool_response('{"decision":"run","confidence":0.7}'),
    ])
    client._client = fake

    result = client.chat_tool_call(
        "test-model",
        messages=[{"role": "user", "content": "pick"}],
        tool_schema={
            "name": "pick_play",
            "parameters": {
                "type": "object",
                "properties": {
                    "decision": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["decision", "confidence"],
            },
        },
    )

    assert result == {"decision": "run", "confidence": 0.7}
    assert len(fake.chat.completions.calls) == 2
    retry_messages = fake.chat.completions.calls[1]["messages"]
    assert retry_messages[-1]["role"] == "user"
    assert "did not match the required tool schema" in retry_messages[-1]["content"]


def test_nim_client_repairs_missing_required_tool_field_once():
    client = NimClient(api_key="test-key", rate_limiter=NoopLimiter(), max_attempts=1)
    fake = FakeClient([
        tool_response('{"decision":"run"}'),
        tool_response('{"decision":"run","confidence":0.7}'),
    ])
    client._client = fake

    result = client.chat_tool_call(
        "test-model",
        messages=[{"role": "user", "content": "pick"}],
        tool_schema={
            "name": "pick_play",
            "parameters": {
                "type": "object",
                "properties": {
                    "decision": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["decision", "confidence"],
            },
        },
    )

    assert result["confidence"] == 0.7
    assert len(fake.chat.completions.calls) == 2
