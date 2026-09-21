"""Autorun manager for orchestrating multiple game cycles."""

import asyncio
import logging
import random
from datetime import datetime
from typing import Any, Callable, Optional

from .config_loader import AutorunConfig

logger = logging.getLogger(__name__)


class AutorunManager:
    """Manages automated game execution across multiple locations."""

    def __init__(self, game_manager, ui_callback: Optional[Callable] = None):
        """Initialize autorun manager.

        Args:
            game_manager: AIGameManager instance to control games
            ui_callback: Optional callback for UI updates
        """
        self.game_manager = game_manager
        self.ui_callback = ui_callback

        self.config: Optional[AutorunConfig] = None
        self.is_running = False
        self.should_stop = False
        self.current_location_idx = 0
        self.game_ended_event = asyncio.Event()

        self.games_completed = 0
        self.games_skipped = 0
        self.start_time: Optional[datetime] = None

    def _notify_ui(self, event_type: str, data: Any = None):
        """Notify UI of autorun events."""
        if self.ui_callback:
            try:
                self.ui_callback(event_type, data or {})
            except Exception as e:
                logger.error(f"UI callback error: {e}")

    async def start_autorun(self, config: AutorunConfig):
        """Start the autorun sequence.

        Args:
            config: Autorun configuration

        Raises:
            RuntimeError: If autorun is already running
        """
        if self.is_running:
            raise RuntimeError("Autorun is already running")

        logger.info("🚀 Starting autorun sequence")
        self.config = config
        self.is_running = True
        self.should_stop = False
        self.current_location_idx = 0
        self.games_completed = 0
        self.games_skipped = 0
        self.start_time = datetime.now()

        if config.prompts_file:
            logger.info(f"📝 Using custom prompts file: {config.prompts_file}")
            from src.llm.prompt_manager import PromptManager

            self.game_manager.llm_client.prompt_manager = PromptManager(
                default_prompts_file=config.prompts_file
            )

        if config.game_history_dir:
            logger.info(f"📁 Using custom game history dir: {config.game_history_dir}")
            self.game_manager.llm_client.game_history_dir_override = (
                config.game_history_dir
            )

        if config.logs_dir:
            logger.info(f"📂 Using custom logs dir: {config.logs_dir}")
            from src.utils.game_logger import game_logger

            game_logger.set_logs_dir(config.logs_dir)

        self.game_manager.autorun_callback = self._on_game_ended

        self._notify_ui(
            "autorun_started",
            {
                "total_locations": len(config.assigned_locations),
                "players": config.players,
                "spy_idx": config.assigned_spy_idx,
            },
        )

        try:
            await self._run_autorun_cycle()
        except Exception as e:
            logger.error(f"Autorun failed: {e}", exc_info=True)
            self._notify_ui("autorun_error", {"error": str(e)})
        finally:
            await self._cleanup()

    async def _run_autorun_cycle(self):
        """Run the complete autorun cycle through all locations."""
        total_locations = len(self.config.assigned_locations)

        for idx in range(total_locations):
            if self.should_stop:
                logger.info("⏹️ Autorun stopped by user")
                self._notify_ui(
                    "autorun_stopped",
                    {"completed": self.games_completed, "skipped": self.games_skipped},
                )
                break

            self.current_location_idx = idx
            location = self.config.assigned_locations[idx]

            logger.info(f"{'=' * 60}")
            logger.info(f"🎮 Game {idx + 1}/{total_locations}: {location}")
            logger.info(f"{'=' * 60}")

            self._notify_ui(
                "autorun_game_starting",
                {
                    "game_number": idx + 1,
                    "total_games": total_locations,
                    "location": location,
                },
            )

            try:
                await self._setup_and_start_game(location)

                logger.info("⏳ Waiting for game to complete...")
                await self.game_ended_event.wait()

                self.games_completed += 1
                logger.info(
                    f"✅ Game {idx + 1}/{total_locations} completed: {location}"
                )

                if idx < total_locations - 1:
                    logger.info("⏳ Waiting 5 seconds before next game...")
                    self._notify_ui("autorun_buffer", {"seconds": 5})
                    await asyncio.sleep(5)

                self.game_ended_event.clear()

            except Exception as e:
                logger.error(f"❌ Failed to run game for location '{location}': {e}")
                self.games_skipped += 1
                self._notify_ui(
                    "autorun_game_error", {"location": location, "error": str(e)}
                )

                logger.info(f"⏭️ Skipping to next location...")
                await asyncio.sleep(2)

        duration = (datetime.now() - self.start_time).total_seconds()
        logger.info(f"{'=' * 60}")
        logger.info("🏁 AUTORUN COMPLETE!")
        logger.info(f"{'=' * 60}")
        logger.info(f"✅ Games completed: {self.games_completed}")
        logger.info(f"⏭️ Games skipped: {self.games_skipped}")
        logger.info(f"⏱️ Total duration: {duration:.1f}s")
        logger.info(f"{'=' * 60}")

        self._notify_ui(
            "autorun_complete",
            {
                "completed": self.games_completed,
                "skipped": self.games_skipped,
                "duration_seconds": duration,
            },
        )

    async def _setup_and_start_game(self, location: str):
        """Setup and start a single game.

        Args:
            location: Location to assign for this game
        """

        original_spy_idx = self.config.assigned_spy_idx
        original_spy_model = self.config.get_spy_model_type()

        players_to_create = self.config.players.copy()

        if self.config.shuffle_player_order:
            logger.info("🔀 Shuffling player order...")
            logger.info(f"   Original order: {players_to_create}")
            logger.info(
                f"   Original spy: {original_spy_model} at index {original_spy_idx}"
            )

            random.shuffle(players_to_create)
            logger.info(f"   Shuffled order: {players_to_create}")

        logger.info(f"Creating game with players: {players_to_create}")
        game_id = await self.game_manager.create_game_with_types(
            ai_types=players_to_create, game_id=None
        )

        logger.info(f"Game created: {game_id}")

        await asyncio.sleep(1)

        game_state = await self.game_manager.get_game_info()
        if not game_state:
            raise RuntimeError("Failed to get game state after creation")

        players = game_state.get("players", [])
        if len(players) != len(self.config.players):
            logger.warning(
                f"Expected {len(self.config.players)} players, but got {len(players)}"
            )

        spy_player_id = None
        spy_name = None
        new_spy_idx = None

        if self.config.shuffle_player_order:
            logger.info(
                f"🔍 Looking for original spy ({original_spy_model}) in shuffled player list..."
            )

            original_type_counts = {}
            for i, player_type in enumerate(self.config.players):
                if player_type not in original_type_counts:
                    original_type_counts[player_type] = []
                original_type_counts[player_type].append(i)

            spy_occurrence = original_type_counts[original_spy_model].index(
                original_spy_idx
            )

            shuffled_type_counts = {}
            for i, player_type in enumerate(players_to_create):
                if player_type not in shuffled_type_counts:
                    shuffled_type_counts[player_type] = []
                shuffled_type_counts[player_type].append(i)

            if original_spy_model in shuffled_type_counts and spy_occurrence < len(
                shuffled_type_counts[original_spy_model]
            ):
                new_spy_idx = shuffled_type_counts[original_spy_model][spy_occurrence]
                spy_player_id = players[new_spy_idx]["player_id"]
                spy_name = players[new_spy_idx].get("name", "Unknown")
                logger.info(
                    f"   Found original spy at new index {new_spy_idx}: {spy_name}"
                )
            else:
                raise RuntimeError(
                    f"Could not find original spy player {original_spy_model} in shuffled list"
                )
        else:
            spy_idx = self.config.assigned_spy_idx
            if spy_idx >= len(players):
                raise RuntimeError(
                    f"Spy index {spy_idx} out of range for {len(players)} players"
                )

            new_spy_idx = spy_idx
            spy_player_id = players[spy_idx]["player_id"]
            spy_name = players[spy_idx].get("name", "Unknown")

        logger.info(
            f"Assigning spy: {spy_name} (ID: {spy_player_id}, index: {new_spy_idx})"
        )

        try:
            await self.game_manager.assign_spy(spy_player_id, self.config.auth_key)
            logger.info(f"✅ Spy assigned: {spy_name}")
        except Exception as e:
            logger.error(f"Failed to assign spy: {e}")
            raise

        logger.info(f"Assigning location: {location}")
        try:
            await self.game_manager.assign_location(location, self.config.auth_key)
            logger.info(f"✅ Location assigned: {location}")
        except Exception as e:
            logger.error(f"Failed to assign location '{location}': {e}")
            raise

        logger.info("Starting game...")
        await self.game_manager.start_game()
        logger.info("✅ Game started!")

    def _on_game_ended(self, event_data):
        """Callback when game ends.

        Args:
            event_data: Game ended event data
        """
        logger.info("🏁 Game ended event received")
        winner = event_data.get("winner", "Unknown")
        reason = event_data.get("reason", "Unknown")
        logger.info(f"   Winner: {winner}")
        logger.info(f"   Reason: {reason}")

        self.game_ended_event.set()

    def stop_autorun(self):
        """Request to stop the autorun sequence."""
        if not self.is_running:
            logger.warning("Autorun is not running")
            return

        logger.info("🛑 Stopping autorun after current game...")
        self.should_stop = True
        self._notify_ui("autorun_stopping", {})

    async def _cleanup(self):
        """Cleanup after autorun completes or stops."""
        self.is_running = False

        if hasattr(self.game_manager, "autorun_callback"):
            self.game_manager.autorun_callback = None

        logger.info("🧹 Autorun cleanup complete")

    def get_status(self) -> dict:
        """Get current autorun status.

        Returns:
            Dictionary with current status information
        """
        if not self.is_running:
            return {"running": False, "message": "Autorun is not active"}

        total = len(self.config.assigned_locations)
        current = self.current_location_idx + 1
        location = self.config.assigned_locations[self.current_location_idx]

        elapsed = (datetime.now() - self.start_time).total_seconds()

        return {
            "running": True,
            "current_game": current,
            "total_games": total,
            "current_location": location,
            "completed": self.games_completed,
            "skipped": self.games_skipped,
            "elapsed_seconds": elapsed,
        }
