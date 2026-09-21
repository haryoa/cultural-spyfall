"""Player models for SpyFall game.

This module defines the Player class and related enums for representing
players in the SpyFall game.
"""

from enum import Enum


class UserType(Enum):
    """Enumeration of different user types in the game.

    Defines whether a player is a human user or an AI player.
    """

    SLACK_USER = "slack_user"
    DISCORD_USER = "discord_user"
    AI_USER = "ai_user"


class Player:
    """Represents a player in the SpyFall game.

    A player can be either a human user (from Slack) or an AI player.
    Each player has a unique ID and display name.

    Attributes:
        player_id (str): Unique identifier for the player.
        name (str): Display name of the player.
        user_type (UserType): Type of user (human or AI).
    """

    def __init__(
        self,
        player_id: str,
        name: str,
        user_type: UserType = UserType.DISCORD_USER,
    ):
        """Initialize a new player.

        Args:
            player_id: Unique identifier for the player.
            name: Display name of the player.
            user_type: Type of user. Defaults to DISCORD_USER.
        """
        self.player_id = player_id
        self.name = name
        self.user_type = user_type
        self.total_score = 0

    def __eq__(self, other):
        """Check equality between players.

        Two players are considered equal if they have the same player_id.

        Args:
            other: The object to compare with.

        Returns:
            True if both objects are Players with the same player_id, False otherwise.
        """
        if isinstance(other, Player):
            return self.player_id == other.player_id
        return False

    def __hash__(self):
        """Return hash for the player.

        Players are hashed based on their player_id to allow them to be used
        as dictionary keys (e.g., for vote tracking).

        Returns:
            Hash value based on player_id.
        """
        return hash(self.player_id)
