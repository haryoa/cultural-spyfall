"""Game manager for Discord bot - tracks active games and channels."""

import logging
from dataclasses import dataclass
from typing import Dict, Optional, Set

logger = logging.getLogger(__name__)


@dataclass
class GameSession:
    """Represents an active game session in Discord."""

    game_id: str
    channel_id: int
    creator_id: int
    players: Set[int]
    created_at: float

    def add_player(self, user_id: int):
        """Add a player to the game session."""
        self.players.add(user_id)

    def remove_player(self, user_id: int):
        """Remove a player from the game session."""
        self.players.discard(user_id)

    def is_player(self, user_id: int) -> bool:
        """Check if user is in this game."""
        return user_id in self.players


class DiscordGameManager:
    """Manages active SpyFall games in Discord channels."""

    def __init__(self):
        """Initialize the game manager."""

        self.games: Dict[str, GameSession] = {}

        self.channel_games: Dict[int, str] = {}

        self.user_games: Dict[int, str] = {}

    def create_game(
        self, game_id: str, channel_id: int, creator_id: int
    ) -> GameSession:
        """Create a new game session.

        Args:
            game_id: The game ID from FastAPI
            channel_id: Discord channel ID
            creator_id: Discord user ID of creator

        Returns:
            Created GameSession

        Raises:
            ValueError: If channel already has an active game
        """
        if channel_id in self.channel_games:
            existing_game_id = self.channel_games[channel_id]
            raise ValueError(f"Channel already has active game: {existing_game_id}")

        import time

        session = GameSession(
            game_id=game_id,
            channel_id=channel_id,
            creator_id=creator_id,
            players={creator_id},
            created_at=time.time(),
        )

        self.games[game_id] = session
        self.channel_games[channel_id] = game_id
        self.user_games[creator_id] = game_id

        logger.info(
            f"Created game {game_id} in channel {channel_id} by user {creator_id}"
        )
        return session

    def delete_game(self, game_id: str) -> bool:
        """Delete a game session.

        Args:
            game_id: The game ID to delete

        Returns:
            True if game was deleted, False if not found
        """
        if game_id not in self.games:
            return False

        session = self.games[game_id]

        self.channel_games.pop(session.channel_id, None)

        for user_id in session.players:
            if self.user_games.get(user_id) == game_id:
                del self.user_games[user_id]

        del self.games[game_id]

        logger.info(f"Deleted game {game_id}")
        return True

    def get_game_by_id(self, game_id: str) -> Optional[GameSession]:
        """Get game session by game ID.

        Args:
            game_id: The game ID

        Returns:
            GameSession or None if not found
        """
        return self.games.get(game_id)

    def get_game_by_channel(self, channel_id: int) -> Optional[GameSession]:
        """Get game session by Discord channel ID.

        Args:
            channel_id: Discord channel ID

        Returns:
            GameSession or None if no game in channel
        """
        game_id = self.channel_games.get(channel_id)
        if game_id:
            return self.games.get(game_id)
        return None

    def get_game_by_user(self, user_id: int) -> Optional[GameSession]:
        """Get game session that a user is in.

        Args:
            user_id: Discord user ID

        Returns:
            GameSession or None if user not in any game
        """
        game_id = self.user_games.get(user_id)
        if game_id:
            return self.games.get(game_id)
        return None

    def add_player_to_game(self, game_id: str, user_id: int) -> bool:
        """Add a player to a game session.

        Args:
            game_id: The game ID
            user_id: Discord user ID

        Returns:
            True if player was added, False if game not found
        """
        session = self.games.get(game_id)
        if not session:
            return False

        old_game_id = self.user_games.get(user_id)
        if old_game_id and old_game_id != game_id:
            self.remove_player_from_game(old_game_id, user_id)

        session.add_player(user_id)
        self.user_games[user_id] = game_id

        logger.info(f"Added player {user_id} to game {game_id}")
        return True

    def remove_player_from_game(self, game_id: str, user_id: int) -> bool:
        """Remove a player from a game session.

        Args:
            game_id: The game ID
            user_id: Discord user ID

        Returns:
            True if player was removed, False if game not found
        """
        session = self.games.get(game_id)
        if not session:
            return False

        session.remove_player(user_id)

        if self.user_games.get(user_id) == game_id:
            del self.user_games[user_id]

        logger.info(f"Removed player {user_id} from game {game_id}")
        return True

    def is_user_in_game(self, user_id: int, game_id: str = None) -> bool:
        """Check if user is in a game.

        Args:
            user_id: Discord user ID
            game_id: Optional specific game ID to check

        Returns:
            True if user is in the specified game (or any game if game_id is None)
        """
        user_game_id = self.user_games.get(user_id)

        if game_id:
            return user_game_id == game_id
        else:
            return user_game_id is not None

    def can_user_join_channel_game(
        self, user_id: int, channel_id: int
    ) -> tuple[bool, str]:
        """Check if user can join a game in a specific channel.

        Args:
            user_id: Discord user ID
            channel_id: Discord channel ID

        Returns:
            Tuple of (can_join, reason)
        """

        current_game = self.get_game_by_user(user_id)
        if current_game and current_game.channel_id != channel_id:
            return False, f"You're already in a game in <#{current_game.channel_id}>"

        channel_game = self.get_game_by_channel(channel_id)
        if not channel_game:
            return False, "No active game in this channel"

        if current_game and current_game.game_id == channel_game.game_id:
            return False, "You're already in this game"

        return True, "Can join"

    def list_games(self) -> Dict[str, GameSession]:
        """List all active games.

        Returns:
            Dictionary of game_id -> GameSession
        """
        return self.games.copy()

    def get_stats(self) -> Dict[str, int]:
        """Get statistics about active games.

        Returns:
            Dictionary with game statistics
        """
        total_players = len(self.user_games)
        active_channels = len(self.channel_games)

        return {
            "active_games": len(self.games),
            "active_channels": active_channels,
            "total_players": total_players,
            "average_players_per_game": total_players / len(self.games)
            if self.games
            else 0,
        }
