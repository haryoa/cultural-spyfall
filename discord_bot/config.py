"""Configuration settings for Discord SpyFall bot."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


class Config:
    """Configuration class for Discord bot."""

    DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

    FASTAPI_BASE_URL = os.getenv("FASTAPI_BASE_URL", "http://localhost:8000")
    FASTAPI_WS_URL = os.getenv("FASTAPI_WS_URL", "ws://localhost:8000")

    COMMAND_PREFIX = "!"
    DEBUG = os.getenv("DEBUG", "False").lower() == "true"
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

    MAX_PLAYERS_PER_GAME = 8
    MIN_PLAYERS_TO_START = 3

    TIMER_WARNINGS = [30, 10]

    @classmethod
    def validate(cls):
        """Validate required configuration."""
        if not cls.DISCORD_TOKEN:
            raise ValueError("DISCORD_TOKEN environment variable is required")

        return True
