"""API models for SpyFall FastAPI backend.

This module defines Pydantic models for request/response serialization.
"""

from typing import Dict, List, Optional

from pydantic import BaseModel


class PlayerCreateRequest(BaseModel):
    """Request model for creating a player."""

    player_id: str
    name: str
    user_type: str = "discord_user"


class PlayerResponse(BaseModel):
    """Response model for player information."""

    player_id: str
    name: str
    user_type: str


class GameCreateRequest(BaseModel):
    """Request model for creating a new game."""

    game_id: Optional[str] = None
    creator_player_id: str
    creator_name: Optional[str] = None
    game_mode: str = "structured"


class GameResponse(BaseModel):
    """Response model for game information."""

    game_id: str
    phase: str
    round_active: bool
    num_rounds: int
    num_players: int
    current_questioner: Optional[str] = None
    spy: Optional[str] = None
    target_guess: Optional[str] = None
    game_mode: str = "structured"

    current_cycle: Optional[int] = None
    max_cycles: Optional[int] = None
    round_robin_turn: Optional[int] = None


class GameStateResponse(BaseModel):
    """Full game state response for debugging/admin."""

    game_id: str
    phase: str
    round_active: bool
    num_rounds: int
    players: List[PlayerResponse]
    current_questioner: Optional[str] = None
    spy_id: Optional[str] = None
    location: Optional[str] = None
    votes: Dict[str, List[str]] = {}
    available_guesses: List[str] = []
    cycle: Optional[int] = None


class QuestionRequest(BaseModel):
    """Request model for asking a question."""

    questioner_id: str
    target_id: str
    question: str


class AnswerRequest(BaseModel):
    """Request model for answering a question."""

    answerer_id: str
    answer: str


class SpyGuessRequest(BaseModel):
    """Request model for spy location guess."""

    spy_id: str
    guess: str


class SkipSpyGuessRequest(BaseModel):
    """Request model for skipping spy guess phase."""

    player_id: str


class AssignSpyRequest(BaseModel):
    """Request model for manually assigning spy (testing/debug)."""

    admin_key: str
    new_spy_id: Optional[str] = None


class AssignLocationRequest(BaseModel):
    """Request model for manually assigning location (testing/debug)."""

    admin_key: str
    location: Optional[str] = None


class StructuredVoteRequest(BaseModel):
    """Request model for structured edition voting."""

    voter_id: str
    target_player_id: Optional[str] = None


class KickPlayerRequest(BaseModel):
    """Request model for kicking a player."""

    admin_id: str
    target_player_id: str


class LeaveGameRequest(BaseModel):
    """Request model for leaving a game."""

    player_id: str


class SurrenderRequest(BaseModel):
    """Request model for player surrender."""

    player_id: str


class TimerEvent(BaseModel):
    """Timer event model for WebSocket messages."""

    type: str
    game_id: str
    phase: str
    remaining: Optional[int] = None
    duration: Optional[int] = None


class GameEvent(BaseModel):
    """General game event model for WebSocket messages."""

    type: str
    game_id: str
    data: dict


class ErrorResponse(BaseModel):
    """Error response model."""

    error: str
    message: str
    details: Optional[dict] = None
