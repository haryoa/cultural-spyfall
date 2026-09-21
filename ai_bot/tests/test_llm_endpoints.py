"""Check compatibility with standard chat endpoints and OpenRouter."""

import json

import httpx
import pytest
from config import Config
from openai import AsyncOpenAI

from src.llm import openai_client


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("router_key", "prefer_router", "expected_router"),
    [
        (None, True, False),
        ("router-test-key", False, False),
        ("router-test-key", True, True),
    ],
)
async def test_chat_endpoint_request_and_plain_text_response(
    monkeypatch, router_key, prefer_router, expected_router
):
    monkeypatch.setattr(Config, "OPENROUTER_API_KEY", router_key)
    monkeypatch.setattr(Config, "OPENAI_API_KEY", "local-test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://model.test:8080/v1")
    requests = []

    def handle(request):
        requests.append(request)
        body = json.loads(request.content)
        assert body["model"] == "google/gemma-3-12b-it"
        assert body["messages"] == [{"role": "user", "content": "Answer briefly."}]
        assert body["temperature"] == 1.0
        assert body["max_tokens"] == 128
        if expected_router:
            assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
            assert request.headers["authorization"] == "Bearer router-test-key"
            assert body["reasoning"]["enabled"] is True
            assert request.headers["x-title"] == "SpyFall AI Bot"
        else:
            assert str(request.url) == "http://model.test:8080/v1/chat/completions"
            assert request.headers["authorization"] == "Bearer local-test-key"
            assert "reasoning" not in body
            assert "x-title" not in request.headers
        return httpx.Response(
            200,
            json={
                "id": "test-completion",
                "object": "chat.completion",
                "created": 0,
                "model": body["model"],
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": "I go with friends.",
                        },
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    def make_client(**kwargs):
        return AsyncOpenAI(
            **kwargs,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
            max_retries=0,
        )

    monkeypatch.setattr(openai_client, "AsyncOpenAI", make_client)
    client = openai_client.LLMClient(use_openrouter=prefer_router)
    try:
        response = await client.get_completion(
            [{"role": "user", "content": "Answer briefly."}],
            model="gemma12b",
            max_tokens=128,
        )
        assert response.action_content == "I go with friends."
        assert len(requests) == 1
    finally:
        await client.client.close()
