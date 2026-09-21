"""Unified game configuration loader for SpyFall backend."""

import logging
import os
import random
from glob import glob
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import yaml
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger(__name__)


class GameConfig:
    """Centralized configuration for all game settings."""

    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(GameConfig, cls).__new__(cls)
        return cls._instance

    def __init__(self, config_file: str = "default.yaml"):
        if self._config is None:
            self._load_config(config_file)

    def _load_config(self, config_file: str):
        """Load the game configuration from YAML file."""

        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        config_path = os.path.join(backend_dir, "config", config_file)

        try:
            with open(config_path, "r", encoding="utf-8") as file:
                self._config = yaml.safe_load(file)
            logger.info(f"Loaded game configuration from {config_path}")

            self._load_entities(backend_dir)

        except FileNotFoundError:
            logger.error(f"Game configuration file not found at {config_path}")

            self._config = self._get_fallback_config()
        except yaml.YAMLError as e:
            logger.error(f"Error parsing game configuration YAML: {e}")
            self._config = self._get_fallback_config()

    def _load_entities(self, backend_dir: str):
        """Load entities from the configured entities file."""
        entities_config = self._config.get("entities", {})

        env_entities_file = os.getenv("ENTITIES_CONFIG_FILE")
        if env_entities_file:
            if os.path.isabs(env_entities_file):
                entities_path = env_entities_file
            else:
                entities_path = os.path.join(backend_dir, "config", env_entities_file)
            logger.info(
                f"Using entities file from environment variable: {entities_path}"
            )
        else:
            entities_file = entities_config.get("config_file", "normal/en.yaml")
            entities_path = os.path.join(backend_dir, "config", entities_file)

        try:
            with open(entities_path, "r", encoding="utf-8") as file:
                entities_data = yaml.safe_load(file)
                self._entities = entities_data.get("entities", [])
            logger.info(f"Loaded {len(self._entities)} entities from {entities_path}")
        except FileNotFoundError:
            logger.error(f"Entities file not found at {entities_path}")
            self._entities = ["Beach", "Airport", "School", "Restaurant", "Hospital"]
        except yaml.YAMLError as e:
            logger.error(f"Error parsing entities YAML: {e}")
            self._entities = ["Beach", "Airport", "School", "Restaurant", "Hospital"]

    def _get_fallback_config(self) -> Dict[str, Any]:
        """Get fallback configuration if YAML loading fails."""

        self._entities = ["Beach", "Airport", "School", "Restaurant", "Hospital"]

        return {
            "entities": {"config_file": "normal/en.yaml", "max_entities_per_game": 30},
            "game": {
                "min_players": 3,
                "max_players": 8,
                "available_modes": ["structured", "classic"],
                "default_mode": "structured",
            },
            "timers": {
                "normal": {
                    "player_question": 90,
                    "player_answer": 90,
                    "call_spy_guess_location": 30,
                    "call_votes": 30,
                    "vote_time": 30,
                    "spy_guess_location": 30,
                    "accusation_vote": 30,
                },
                "test": {
                    "player_question": 2,
                    "player_answer": 2,
                    "call_spy_guess_location": 2,
                    "call_votes": 2,
                    "vote_time": 2,
                    "spy_guess_location": 2,
                    "accusation_vote": 2,
                },
            },
            "admin": {
                "generate_admin_key_file": True,
                "admin_key_file_path": "/tmp/spyfall_admin_key.txt",
                "save_game_history": True,
                "game_history_directory": "game_history",
            },
            "api": {
                "allow_origins": ["*"],
                "allow_credentials": True,
                "allow_methods": ["*"],
                "allow_headers": ["*"],
                "rate_limit_enabled": False,
                "max_requests_per_minute": 100,
            },
        }

    def get_all_entities(self) -> List[str]:
        """Get the complete list of all available entities."""
        return getattr(self, "_entities", [])

    def get_entities_for_game(self, max_count: Optional[int] = None) -> List[str]:
        """Get entities for a game, optionally limited to max_count."""
        all_entities = self.get_all_entities()

        if max_count is None:
            max_count = self.get_max_entities_per_game()

        if len(all_entities) <= max_count:
            return all_entities

        return random.sample(all_entities, max_count)

    def is_valid_entity(self, entity: str) -> bool:
        """Check if an entity is valid."""
        return entity in self.get_all_entities()

    def get_played_locations_from_history(self) -> Set[str]:
        """Get all locations that have been played from game history files.

        Returns:
            Set of location names that have been used in previous games
        """
        played_locations = set()

        try:
            history_dir = self.get_game_history_directory()

            history_patterns = [
                os.path.join(history_dir, "*.yaml"),
                os.path.join("game_history", "*.yaml"),
                os.path.join("..", "ai_bot", "game_history_*", "*.yaml"),
            ]

            for pattern in history_patterns:
                history_files = glob(pattern)
                if history_files:
                    logger.info(
                        f"Found {len(history_files)} history files with pattern: {pattern}"
                    )

                    for file_path in history_files:
                        try:
                            with open(file_path, "r", encoding="utf-8") as f:
                                game_data = yaml.safe_load(f)

                                location = None

                                if (
                                    isinstance(game_data, dict)
                                    and "backend_recap" in game_data
                                ):
                                    location = game_data["backend_recap"].get(
                                        "location"
                                    )

                                elif (
                                    isinstance(game_data, dict)
                                    and "game_result" in game_data
                                ):
                                    location = game_data["game_result"].get("location")

                                elif (
                                    isinstance(game_data, dict)
                                    and "location" in game_data
                                ):
                                    location = game_data["location"]

                                if location and isinstance(location, str):
                                    played_locations.add(location)

                        except Exception as e:
                            logger.debug(
                                f"Could not read history file {file_path}: {e}"
                            )
                            continue

                    if played_locations:
                        break

            logger.info(
                f"Found {len(played_locations)} unique played locations from history"
            )

        except Exception as e:
            logger.warning(f"Error scanning game history for played locations: {e}")

        return played_locations

    def get_unused_entities(self) -> List[str]:
        """Get entities that haven't been played yet.

        Returns:
            List of location names that haven't been used in previous games
        """
        all_entities = self.get_all_entities()
        played_locations = self.get_played_locations_from_history()

        unused = [entity for entity in all_entities if entity not in played_locations]

        logger.info(
            f"Total entities: {len(all_entities)}, Played: {len(played_locations)}, Unused: {len(unused)}"
        )

        return unused

    def is_valid_unused_entity(self, entity: str) -> bool:
        """Check if an entity is valid and hasn't been played yet."""
        return entity in self.get_unused_entities()

    def get_max_entities_per_game(self) -> int:
        """Get the maximum number of entities to use per game."""
        return self._config.get("entities", {}).get("max_entities_per_game", 30)

    def get_min_players(self) -> int:
        """Get minimum number of players."""
        return self._config.get("game", {}).get("min_players", 3)

    def get_max_players(self) -> int:
        """Get maximum number of players."""
        return self._config.get("game", {}).get("max_players", 8)

    def get_available_modes(self) -> List[str]:
        """Get list of available game modes."""
        return self._config.get("game", {}).get(
            "available_modes", ["structured", "classic"]
        )

    def get_default_mode(self) -> str:
        """Get the default game mode."""
        return self._config.get("game", {}).get("default_mode", "structured")

    def get_timer_duration(self, phase: str, test_mode: bool = False) -> int:
        """Get timer duration for a specific phase."""
        timer_mode = "test" if test_mode else "normal"
        timers = self._config.get("timers", {}).get(timer_mode, {})

        fallback_durations = {
            "player_question": 2 if test_mode else 90,
            "player_answer": 2 if test_mode else 90,
            "call_spy_guess_location": 2 if test_mode else 30,
            "call_votes": 2 if test_mode else 30,
            "vote_time": 2 if test_mode else 30,
            "spy_guess_location": 2 if test_mode else 30,
            "accusation_vote": 2 if test_mode else 30,
        }

        return timers.get(phase, fallback_durations.get(phase, 30))

    def get_all_timer_durations(self, test_mode: bool = False) -> Dict[str, int]:
        """Get all timer durations for the specified mode."""
        timer_mode = "test" if test_mode else "normal"
        return self._config.get("timers", {}).get(timer_mode, {})

    def should_generate_admin_key_file(self) -> bool:
        """Check if admin key file should be generated."""
        return self._config.get("admin", {}).get("generate_admin_key_file", True)

    def get_admin_key_file_path(self) -> str:
        """Get the admin key file path."""
        return self._config.get("admin", {}).get(
            "admin_key_file_path", "/tmp/spyfall_admin_key.txt"
        )

    def should_save_game_history(self) -> bool:
        """Check if game history should be saved."""
        return self._config.get("admin", {}).get("save_game_history", True)

    def get_game_history_directory(self) -> str:
        """Get the game history directory."""
        return self._config.get("admin", {}).get(
            "game_history_directory", "game_history"
        )

    def get_cors_settings(self) -> Dict[str, Any]:
        """Get CORS settings for the API."""
        api_config = self._config.get("api", {})
        return {
            "allow_origins": api_config.get("allow_origins", ["*"]),
            "allow_credentials": api_config.get("allow_credentials", True),
            "allow_methods": api_config.get("allow_methods", ["*"]),
            "allow_headers": api_config.get("allow_headers", ["*"]),
        }

    def is_rate_limit_enabled(self) -> bool:
        """Check if rate limiting is enabled."""
        return self._config.get("api", {}).get("rate_limit_enabled", False)

    def get_max_requests_per_minute(self) -> int:
        """Get the maximum requests per minute."""
        return self._config.get("api", {}).get("max_requests_per_minute", 100)


game_config = GameConfig()
