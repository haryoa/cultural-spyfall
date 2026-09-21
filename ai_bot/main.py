#!/usr/bin/env python3
"""Main entry point for AI SpyFall Bot."""

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from config import Config
from src.ui.terminal_app import run_terminal_app


def setup_logging():
    """Setup logging configuration."""
    log_level = getattr(logging, Config.LOG_LEVEL)

    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[],
    )

    logging.getLogger("websockets").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)


async def main():
    """Main entry point."""
    setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("🤖 Starting AI SpyFall Bot...")

    try:
        await run_terminal_app()
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
    except Exception as e:
        logger.error(f"Application error: {e}", exc_info=e)
        return 1

    logger.info("🤖 AI SpyFall Bot shut down")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
