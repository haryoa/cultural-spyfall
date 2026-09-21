class GameStateError(Exception):
    """Exception raised for errors in the game state."""

    def __init__(self, message="Invalid game state operation"):
        self.message = message
        super().__init__(self.message)


class GameStatePlayerFullError(GameStateError):
    """Exception raised when trying to add a player to a full game state."""

    def __init__(self, message="Cannot add player: game state is full"):
        self.message = message
        super().__init__(self.message)
