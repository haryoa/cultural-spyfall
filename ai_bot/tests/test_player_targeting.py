"""LLMs may repeat the internal target ID supplied in their question prompt."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from src.game_manager.ai_game_manager import AIGameManager


@pytest.fixture
def manager():
    manager = object.__new__(AIGameManager)
    manager.game_id = "test-game"
    manager.game_state = {
        "players": [
            {"player_id": "qwen30b_thinking_0dcb4700", "name": "Player AB"},
            {"player_id": "gemini_flash_12345678", "name": "Player CD"},
        ],
        "spy_id": "gemini_flash_12345678",
        "location": "Test food",
    }
    return manager


@pytest.mark.parametrize("target", ["Player AB", "qwen30b_thinking_0dcb4700", "  Player AB  "])
def test_target_name_or_id_resolves_to_current_player(manager, target):
    assert manager._get_player_id_by_name(target) == "qwen30b_thinking_0dcb4700"


@pytest.mark.parametrize("target", ["qwen30b_thinking", "qwen30b_thinking_foreign", "Player ZZ", "", None, {"name": "Player AB"}])
def test_unknown_or_malformed_target_is_not_guessed(manager, target):
    assert manager._get_player_id_by_name(target) is None


@pytest.mark.asyncio
async def test_question_accepts_internal_id_and_records_display_name(manager, monkeypatch):
    monkeypatch.setattr("src.game_manager.ai_game_manager.asyncio.sleep", AsyncMock())
    manager.pending_question_generation = set()
    manager.llm_client = SimpleNamespace(
        router=SimpleNamespace(llm_configs={"qwen30b_thinking": {}, "gemini_flash": {}}),
        generate_question=AsyncMock(return_value=("Is it served hot?", "qwen30b_thinking_0dcb4700")),
    )
    manager.backend_client = SimpleNamespace(ask_question=AsyncMock(), surrender=AsyncMock())
    manager.history_manager = SimpleNamespace(add_event=Mock())
    await manager._auto_ask_question_for_ai_player("gemini_flash_12345678")
    manager.backend_client.ask_question.assert_awaited_once_with(
        "test-game", "gemini_flash_12345678", "qwen30b_thinking_0dcb4700", "Is it served hot?"
    )
    manager.backend_client.surrender.assert_not_awaited()
    assert manager.history_manager.add_event.call_args.kwargs["target_name"] == "Player AB"
    assert not manager.pending_question_generation
