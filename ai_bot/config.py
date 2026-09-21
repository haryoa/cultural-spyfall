"""Configuration settings for AI SpyFall Bot."""

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


class Config:
    """Configuration class for AI bot settings."""

    BACKEND_HOST: str = os.getenv("BACKEND_HOST", "localhost")
    BACKEND_PORT: int = int(os.getenv("BACKEND_PORT", "8000"))
    BACKEND_URL: str = f"http://{BACKEND_HOST}:{BACKEND_PORT}"
    WEBSOCKET_URL: str = f"ws://{BACKEND_HOST}:{BACKEND_PORT}/ws"

    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
    OPENROUTER_API_KEY: Optional[str] = os.getenv("OPENROUTER_API_KEY")
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"

    DEFAULT_MODEL: str = os.getenv("DEFAULT_MODEL", "google/gemma-3-12b-it")

    AI_PLAYER_NAME: str = os.getenv("AI_PLAYER_NAME", "AI_Assistant")

    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    AUTO_PLAY: bool = os.getenv("AUTO_PLAY", "false").lower() == "true"
    CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.7"))

    MAX_CONTEXT_LENGTH: Optional[int] = (
        int(os.getenv("MAX_CONTEXT_LENGTH", "0")) or None
    )
    CONTEXT_WINDOW_TURNS: int = int(os.getenv("CONTEXT_WINDOW_TURNS", "10"))

    PROMPTS_FILE: str = os.getenv("PROMPTS_FILE", "prompts/en.yaml")
    GAME_HISTORY: str = os.getenv("GAME_HISTORY_DIR", "game_history")
    LOGS_DIR: str = os.getenv("LOGS_DIR", "logs")
