"""Verify that stop requests survive runner cleanup and stop queued matchups."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from src.autorun.config_loader import load_autorun_configs
from src.ui.terminal_app import TerminalGameScreen


@pytest.mark.asyncio
async def test_stop_survives_cleanup_and_skips_remaining_matchups(monkeypatch):
    monkeypatch.setenv("SPYFALL_ADMIN_KEY", "test-only-key")
    manager = SimpleNamespace(
        set_ui_callback=lambda callback: None, autorun_callback=None
    )
    screen = TerminalGameScreen(manager)
    screen.log_message = lambda message: None
    runner = screen.autorun_manager

    async def run_one(config):
        runner.is_running = True
        runner.should_stop = True
        await runner._cleanup()

    runner.start_autorun = AsyncMock(side_effect=run_one)
    await screen._run_sequential_autorun(load_autorun_configs("config/normal/en.yaml"))
    assert runner.start_autorun.await_count == 1
    assert runner.should_stop
    assert not runner.is_running
