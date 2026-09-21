"""Game-specific logging utility for AI bot."""

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional


class GameLogger:
    """Manages game-specific log files similar to game_history structure."""

    def __init__(self):
        """Initialize the game logger."""
        logs_dir_name = os.environ.get("LOGS_DIR", "logs")
        self.logs_dir = Path(__file__).parent.parent.parent / logs_dir_name
        self.logs_dir.mkdir(exist_ok=True)
        self.current_game_id: Optional[str] = None
        self.current_handler: Optional[logging.FileHandler] = None
        self.root_logger = logging.getLogger()

    def set_logs_dir(self, logs_dir: str):
        """Set custom logs directory (relative to ai_bot folder).

        Args:
            logs_dir: Path to logs directory (e.g. 'logs_exp/food_egy_lang_egy')
        """
        self.logs_dir = Path(__file__).parent.parent.parent / logs_dir
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    def start_game_logging(self, game_id: str) -> str:
        """Start logging for a new game.

        Args:
            game_id: The game identifier

        Returns:
            str: The filepath of the new log file
        """

        if self.current_handler:
            self.root_logger.removeHandler(self.current_handler)
            self.current_handler.close()

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}_{game_id}.log"
        filepath = self.logs_dir / filename

        self.current_handler = logging.FileHandler(str(filepath))
        self.current_handler.setLevel(logging.DEBUG)

        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        self.current_handler.setFormatter(formatter)

        self.root_logger.addHandler(self.current_handler)

        self.current_game_id = game_id

        logger = logging.getLogger(__name__)
        logger.info(f"🎮 Started logging for game {game_id}")

        return str(filepath)

    def end_game_logging(self):
        """End logging for the current game."""
        if self.current_handler:
            logger = logging.getLogger(__name__)
            logger.info(f"🎮 Ended logging for game {self.current_game_id}")

            self.root_logger.removeHandler(self.current_handler)
            self.current_handler.close()
            self.current_handler = None
            self.current_game_id = None

    def get_current_log_file(self) -> Optional[str]:
        """Get the current log file path.

        Returns:
            Optional[str]: Current log file path or None if no game is active
        """
        if self.current_handler and hasattr(self.current_handler, "baseFilename"):
            return self.current_handler.baseFilename
        return None


game_logger = GameLogger()
