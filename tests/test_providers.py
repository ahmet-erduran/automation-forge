import json

import httpx
import pytest

from forge.config import Settings
from forge.errors import WorkflowError
from forge.llm import HttpProvider

ANSWER = '{"summary":"completed"}'


@pytest.mark.parametrize(
    ("name", "suffix", "header", "envelope"),
    [
        (
            "openai",
            "/chat/completions",
            "Authorization",
            {
                "choices": [{"message": {"content": ANSWER}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7},
            },
        ),
        (
            "anthropic",
            "/messages",
            "x-api-key",
            {
                "content": [{"type": "text", "text": ANSWER}],
                "usage": {"input_tokens": 11, "output_tokens": 7},
            },
        ),
        (
            "ollama",
            "/api/chat",
            "Authorization",
            {
                "message": {"content": ANSWER},
                "prompt_eval_count": 11,
                "eval_count": 7,
            },
        ),
    ],
)
def test_http_contracts(name, suffix, header, envelope):
    config = Settings(
        _env_file=None,
        provider=name,
        llm_model="fixture-model",
        llm_api_key="fixture-key",
        llm_url="https://provider.example",
    )
    calls = []

    def respond(request):
        calls.append(request)
        assert request.url.path.endswith(suffix)
        assert request.headers[header].endswith("fixture-key")
        assert json.loads(request.content)["model"] == config.llm_model
        assert request.extensions["timeout"]["read"] == config.llm_timeout
        return httpx.Response(200, json=envelope)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        completion = HttpProvider(config, client).complete("Summarize", {"content": "example"})
    assert len(calls) == 1
    assert completion.data == {"summary": "completed"}
    assert (completion.input_tokens, completion.output_tokens) == (11, 7)


def test_gemini_native_json_and_token_accounting():
    config = Settings(
        _env_file=None,
        provider="gemini",
        llm_model="fixture-model",
        llm_api_key="fixture-key",
        llm_max_tokens=128,
        llm_retries=0,
    )
    calls = []

    def respond(request):
        calls.append(request)
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.path == "/v1beta/models/fixture-model:generateContent"
        assert request.headers["x-goog-api-key"] == "fixture-key"
        body = json.loads(request.content)
        assert "Summarize" in body["systemInstruction"]["parts"][0]["text"]
        assert body["generationConfig"] == {
            "responseMimeType": "application/json",
            "maxOutputTokens": 128,
        }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "not the answer", "thought": True},
                                {"text": ANSWER},
                            ]
                        }
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 11,
                    "candidatesTokenCount": 7,
                    "thoughtsTokenCount": 3,
                },
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        completion = HttpProvider(config, client).complete("Summarize", {"text": "fixture"})
    assert len(calls) == 1 and completion.data == {"summary": "completed"}
    assert (completion.input_tokens, completion.output_tokens) == (11, 10)


@pytest.mark.parametrize(
    ("responses", "error", "count"),
    [
        ([429, 503, 200], None, 3),
        ([401, 200], "llm_http", 1),
        ([503, 503, 503], "llm_unavailable", 3),
    ],
)
def test_retry_policy(monkeypatch, responses, error, count):
    waits = []
    monkeypatch.setattr("forge.llm.time.sleep", waits.append)
    remaining = iter(responses)
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(
            next(remaining),
            json={
                "choices": [{"message": {"content": "malformed"}}],
                "usage": {"prompt_tokens": 17, "completion_tokens": 1},
            },
        )

    config = Settings(
        _env_file=None, provider="openai", llm_model="test", llm_api_key="fixture-key"
    )
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = HttpProvider(config, client)
        if error:
            with pytest.raises(WorkflowError) as exc:
                provider.complete("test", {})
            assert exc.value.code == error
        else:
            completion = provider.complete("test", {})
            assert completion.data == {} and completion.input_tokens == 17
    assert len(calls) == count and waits == [0.5, 1.0][: count - 1]
