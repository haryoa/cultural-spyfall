"""Empty provider responses must not become game text or obscure API errors."""

import json
import logging
from unittest.mock import AsyncMock

import httpx
import pytest
from config import Config
from openai import AsyncOpenAI, BadRequestError

from src.llm import openai_client


def completion(content, finish="stop", **message_fields):
    return {
        "id": "test-empty-response", "object": "chat.completion", "created": 0,
        "model": "google/gemini-2.5-pro",
        "choices": [{"index": 0, "finish_reason": finish,
                     "message": {"role": "assistant", "content": content, **message_fields}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 8000, "total_tokens": 8100,
                  "completion_tokens_details": {"reasoning_tokens": 8000}},
    }


@pytest.fixture
def client_factory(monkeypatch):
    monkeypatch.setattr(Config, "OPENROUTER_API_KEY", "mock-key")
    sleep = AsyncMock()
    monkeypatch.setattr(openai_client.asyncio, "sleep", sleep)

    def make(responses, status=200):
        requests = []

        def handle(request):
            body = json.loads(request.content)
            assert body["model"] == "google/gemini-2.5-pro"
            assert body["max_tokens"] == 8000
            requests.append(body)
            return httpx.Response(status, json=responses[min(len(requests) - 1, len(responses) - 1)])

        monkeypatch.setattr(openai_client, "AsyncOpenAI", lambda **kwargs: AsyncOpenAI(
            **kwargs, max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle))))
        return openai_client.LLMClient(), requests, sleep

    return make


@pytest.mark.asyncio
@pytest.mark.parametrize("first", [completion(None), completion("  "),
                                   completion(None, reasoning="Private reasoning, not an answer"),
                                   {**completion(None), "choices": []}])
async def test_transient_empty_response_retries_same_model(client_factory, first, caplog):
    client, requests, sleep = client_factory([first, completion("  A valid answer.  ")])
    try:
        with caplog.at_level(logging.WARNING):
            response = await client.get_completion([{"role": "user", "content": "Answer."}], model="gemini_pro")
        assert response.raw_response == "A valid answer."
        assert len(requests) == 2 and requests[0] == requests[1]
        sleep.assert_awaited_once_with(2)
        assert not any(r.levelno >= logging.ERROR for r in caplog.records)
    finally:
        await client.client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [completion(None, "length"), completion(None, "content_filter"),
                                 completion(None, refusal="Refused"), completion(None, "tool_calls")])
async def test_terminal_empty_response_reports_diagnostics_without_retry(client_factory, bad):
    client, requests, sleep = client_factory([bad])
    try:
        with pytest.raises(openai_client.EmptyCompletionError) as caught:
            await client.get_completion([{"role": "user", "content": "Answer."}], model="gemini_pro")
        message = str(caught.value)
        assert '"finish_reason"' in message
        assert '"completion_tokens": 8000' in message
        assert '"reasoning_tokens": 8000' in message
        assert len(requests) == 1
        sleep.assert_not_awaited()
        assert client.router.error_counts["gemini_pro"] == 1
    finally:
        await client.client.close()


@pytest.mark.asyncio
async def test_persistent_empty_content_is_bounded_and_raises_original_error(client_factory):
    client, requests, sleep = client_factory([completion(None)])
    try:
        with pytest.raises(openai_client.EmptyCompletionError, match="No answer text"):
            await client.get_completion([{"role": "user", "content": "Answer."}], model="gemini_pro")
        assert len(requests) == 4
        assert [call.args[0] for call in sleep.await_args_list] == [2, 4, 8]
    finally:
        await client.client.close()


@pytest.mark.asyncio
async def test_provider_error_is_not_replaced_by_missing_fallback_method(client_factory):
    client, requests, sleep = client_factory([{"error": {"message": "Invalid parameter", "type": "invalid_request_error"}}], status=400)
    try:
        with pytest.raises(BadRequestError, match="Invalid parameter"):
            await client.get_completion([{"role": "user", "content": "Answer."}], model="gemini_pro")
        assert len(requests) == 1
        sleep.assert_not_awaited()
    finally:
        await client.client.close()
