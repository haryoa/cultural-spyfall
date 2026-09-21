"""Load actual command cogs without logging into Discord."""

import pytest
from bot import SpyFallBot
from cogs.game_commands import GameCommands
from config import Config


@pytest.mark.asyncio
async def test_bot_commands_register_without_network(monkeypatch):
    monkeypatch.setattr(Config, "DISCORD_TOKEN", "test-only-token")
    bot = SpyFallBot()
    try:
        await bot.add_cog(GameCommands(bot))
        for name in [
            "spyfall create",
            "spyfall join",
            "spyfall start",
            "ask",
            "answer",
            "vote",
            "guess",
            "skipguess",
            "spyfall recap",
            "surrender",
        ]:
            assert bot.get_command(name) is not None, name
        assert bot.intents.message_content
    finally:
        await bot.close()


def test_missing_token_fails_before_connecting(monkeypatch):
    monkeypatch.setattr(Config, "DISCORD_TOKEN", "")
    with pytest.raises(ValueError, match="DISCORD_TOKEN"):
        SpyFallBot()
