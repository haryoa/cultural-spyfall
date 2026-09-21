"""Game manager for handling multiple SpyFall games.

This module manages multiple concurrent SpyFall games and integrates
with the existing SpyFallStateManager.
"""

import asyncio
import logging
import uuid
from typing import Dict, List, Optional

from src.exception import GameStateError
from src.game.model.player import Player, UserType
from src.game.structured_state_manager import StructuredSpyFallStateManager

logger = logging.getLogger(__name__)


class MultiGameManager:
    """Manages multiple concurrent SpyFall games."""

    def __init__(self):
        """Initialize the multi-game manager."""
        self.games: Dict[str, StructuredSpyFallStateManager] = {}
        self.player_to_game: Dict[str, str] = {}
        self.ai_tasks: Dict[str, List[asyncio.Task]] = {}

    def create_game(
        self,
        creator_player_id: str,
        game_id: Optional[str] = None,
        game_mode: str = "structured",
        creator_name: Optional[str] = None,
    ) -> str:
        """Create a new game.

        Args:
            creator_player_id: ID of the player creating the game
            game_id: Optional custom game ID, otherwise generates UUID
            game_mode: Game mode - "classic" or "structured" (default)
            creator_name: Display name for the creator (optional)

        Returns:
            The game ID
        """
        if game_id is None:
            game_id = str(uuid.uuid4())[:8]

        if game_id in self.games:
            raise GameStateError(f"Game {game_id} already exists")

        if game_mode.lower() == "structured":
            manager = StructuredSpyFallStateManager()
        else:
            raise GameStateError(
                f"Invalid game mode: {game_mode}. Must be 'classic' or 'structured'"
            )

        manager.initialize_game()
        self.games[game_id] = manager

        name = creator_name if creator_name else creator_player_id
        creator_player = self.add_player_to_game(game_id, creator_player_id, name)
        if isinstance(manager, StructuredSpyFallStateManager):
            manager.set_admin(creator_player)

        return game_id

    def get_game(self, game_id: str) -> StructuredSpyFallStateManager:
        """Get a game manager by ID.

        Args:
            game_id: The game ID

        Returns:
            The game state manager for the game

        Raises:
            GameStateError: If game doesn't exist
        """
        if game_id not in self.games:
            raise GameStateError(f"Game {game_id} not found")
        return self.games[game_id]

    async def delete_game(self, game_id: str):
        """Delete a game and clean up player mappings.

        Args:
            game_id: The game ID to delete
        """
        if game_id in self.games:
            await self.cancel_ai_tasks(game_id)

            players_to_remove = [
                player_id
                for player_id, gid in self.player_to_game.items()
                if gid == game_id
            ]
            for player_id in players_to_remove:
                del self.player_to_game[player_id]

            if game_id in self.ai_tasks:
                del self.ai_tasks[game_id]

            del self.games[game_id]

    def add_player_to_game(
        self, game_id: str, player_id: str, name: str, user_type: str = "discord_user"
    ) -> Player:
        """Add a player to a game.

        Args:
            game_id: The game ID
            player_id: Unique player identifier
            name: Player display name
            user_type: Type of user (discord_user, ai_user)

        Returns:
            The created Player object

        Raises:
            GameStateError: If game doesn't exist or player already in a game
            GameStatePlayerFullError: If game is full
        """

        if not player_id or player_id is None:
            raise GameStateError("Player ID cannot be empty or None")

        if player_id in self.player_to_game:
            current_game = self.player_to_game[player_id]
            if current_game != game_id:
                raise GameStateError(
                    f"Player {player_id} is already in game {current_game}"
                )

        game_manager = self.get_game(game_id)

        if user_type == "ai_user":
            user_type_enum = UserType.AI_USER
        elif user_type == "discord_user":
            user_type_enum = UserType.DISCORD_USER
        else:
            user_type_enum = UserType.SLACK_USER

        player = Player(player_id, name, user_type_enum)
        game_manager.add_player(player)

        self.player_to_game[player_id] = game_id

        return player

    def remove_player_from_game(self, player_id: str):
        """Remove a player from their current game.

        Args:
            player_id: The player ID to remove
        """
        if player_id not in self.player_to_game:
            return

        game_id = self.player_to_game[player_id]
        game_manager = self.get_game(game_id)

        for player in game_manager.get_players():
            if player.player_id == player_id:
                game_manager.remove_player(player)
                break

        del self.player_to_game[player_id]

    def get_player_game(self, player_id: str) -> Optional[str]:
        """Get the game ID that a player is in.

        Args:
            player_id: The player ID

        Returns:
            Game ID if player is in a game, None otherwise
        """
        return self.player_to_game.get(player_id)

    def get_player_in_game(self, game_id: str, player_id: str) -> Optional[Player]:
        """Get a player object from a specific game.

        Args:
            game_id: The game ID
            player_id: The player ID

        Returns:
            Player object if found, None otherwise
        """
        try:
            game_manager = self.get_game(game_id)
            for player in game_manager.get_players():
                if player.player_id == player_id:
                    return player
        except GameStateError:
            pass
        return None

    def register_ai_task(self, game_id: str, task: asyncio.Task, task_name: str = ""):
        """Register an AI background task for tracking and cancellation.

        Args:
            game_id: The game ID
            task: The asyncio Task to track
            task_name: Optional name for logging
        """
        if game_id not in self.ai_tasks:
            self.ai_tasks[game_id] = []

        self.ai_tasks[game_id].append(task)
        logger.debug(
            f"[AI-TASK] Registered AI task '{task_name}' for game {game_id}. Total: {len(self.ai_tasks[game_id])}"
        )

    async def cancel_ai_tasks(self, game_id: str):
        """Cancel all AI background tasks for a game.

        This should be called whenever a phase transition occurs to prevent
        AI tasks from executing actions in outdated game states.

        Args:
            game_id: The game ID
        """
        if game_id not in self.ai_tasks:
            logger.debug(f"[AI-TASK] No AI tasks to cancel for game {game_id}")
            return

        tasks = self.ai_tasks[game_id]
        if not tasks:
            logger.debug(f"[AI-TASK] No AI tasks to cancel for game {game_id}")
            return

        logger.info(f"[AI-TASK] Cancelling {len(tasks)} AI tasks for game {game_id}")

        for task in tasks:
            if not task.done():
                task.cancel()

        cancelled_count = 0
        for task in tasks:
            try:
                await asyncio.wait_for(task, timeout=0.1)
            except asyncio.CancelledError:
                cancelled_count += 1
            except asyncio.TimeoutError:
                logger.warning(
                    f"[AI-TASK] Task cancellation timed out for game {game_id}"
                )
            except Exception as e:
                logger.warning(f"[AI-TASK] Error during task cancellation: {e}")

        self.ai_tasks[game_id] = []
        logger.info(
            f"[AI-TASK] Cancelled {cancelled_count}/{len(tasks)} AI tasks for game {game_id}"
        )

    def cleanup_finished_ai_tasks(self, game_id: str):
        """Remove completed AI tasks from tracking.

        Args:
            game_id: The game ID
        """
        if game_id not in self.ai_tasks:
            return

        before_count = len(self.ai_tasks[game_id])
        self.ai_tasks[game_id] = [
            task for task in self.ai_tasks[game_id] if not task.done()
        ]
        after_count = len(self.ai_tasks[game_id])

        if before_count != after_count:
            logger.debug(
                f"[AI-TASK] Cleaned up {before_count - after_count} finished AI tasks for game {game_id}"
            )

    def list_games(self) -> List[str]:
        """List all active game IDs.

        Returns:
            List of game IDs
        """
        return list(self.games.keys())

    def get_game_info(self, game_id: str) -> dict:
        """Get basic information about a game.

        Args:
            game_id: The game ID

        Returns:
            Dictionary with game information
        """
        game_manager = self.get_game(game_id)
        game_state = game_manager.get_game_state()

        base_info = {
            "game_id": game_id,
            "phase": game_state.phase.value if game_state else "not_started",
            "round_active": game_state.round_active if game_state else False,
            "num_rounds": game_state.num_rounds if game_state else 0,
            "num_players": game_state.num_players() if game_state else 0,
            "current_questioner": (
                game_state.current_questioner.name
                if game_state and game_state.current_questioner
                else None
            ),
        }

        if isinstance(game_manager, StructuredSpyFallStateManager):
            cycle_info = game_manager.get_cycle_info()
            base_info.update(
                {
                    "game_mode": "structured",
                    "current_cycle": cycle_info["cycle"],
                    "max_cycles": cycle_info["max_cycles"],
                    "round_robin_turn": cycle_info.get("round_robin_turn", 0),
                }
            )
        else:
            base_info.update(
                {
                    "game_mode": "classic",
                }
            )

        return base_info


game_manager = MultiGameManager()
