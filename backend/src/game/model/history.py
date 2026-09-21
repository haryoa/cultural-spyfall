"""Game history models for SpyFall game events.

This module defines structured history events using dataclasses for type safety
and immutability. Each event type has its own model with proper validation.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional, Union


class GameEventType(Enum):
    """Types of game events that can be recorded in history."""

    GAME_START = "game_start"
    REASSIGN_QUESTIONER = "reassign_questioner"
    QUESTION_PHASE_START = "question_phase_start"
    ASK_QUESTION = "ask_question"
    ANSWER_QUESTION = "answer_question"
    SPY_GUESS_ATTEMPT = "spy_guess_attempt"
    SPY_GUESS_LOCATION = "spy_guess_location"
    CALL_VOTE = "call_vote"
    VOTE = "vote"
    VOTE_NO_MAJORITY = "vote_no_majority"
    VOTE_MAJORITY = "vote_majority"
    NO_VOTES = "no_votes"
    SKIP_TURN = "skip_turn"
    TIME_UP = "time_up"
    VOTE_FINAL_NO_MAJORITY = "vote_final_no_majority"
    SURRENDER = "surrender"


@dataclass(frozen=True)
class GameStartEvent:
    """Event recorded when a new game starts."""

    round_number: int
    num_players: int
    first_questioner: str
    action: GameEventType = GameEventType.GAME_START
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "num_players": self.num_players,
            "first_questioner": self.first_questioner,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class ReassignQuestionerEvent:
    """Event recorded when the questioner is reassigned to next player."""

    round_number: int
    new_questioner: str
    action: GameEventType = GameEventType.REASSIGN_QUESTIONER
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "new_questioner": self.new_questioner,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class QuestionPhaseStartEvent:
    """Event recorded when a question phase begins."""

    round_number: int
    questioner: Optional[str]
    action: GameEventType = GameEventType.QUESTION_PHASE_START
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "questioner": self.questioner,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class AskQuestionEvent:
    """Event recorded when a player asks a question."""

    round_number: int
    questioner: str
    target: str
    question: str
    action: GameEventType = GameEventType.ASK_QUESTION
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "questioner": self.questioner,
            "target": self.target,
            "question": self.question,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class AnswerQuestionEvent:
    """Event recorded when a player answers a question."""

    round_number: int
    answerer: str
    answer: str
    action: GameEventType = GameEventType.ANSWER_QUESTION
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "answerer": self.answerer,
            "answer": self.answer,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class SpyGuessAttemptEvent:
    """Event recorded when spy attempts to guess location."""

    round_number: int
    spy: str
    action: GameEventType = GameEventType.SPY_GUESS_ATTEMPT
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "spy": self.spy,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class SpyGuessLocationEvent:
    """Event recorded when spy makes a location guess."""

    round_number: int
    spy: str
    guess: str
    correct: bool
    target: str
    action: GameEventType = GameEventType.SPY_GUESS_LOCATION
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "spy": self.spy,
            "guess": self.guess,
            "correct": self.correct,
            "target": self.target,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class CallVoteEvent:
    """Event recorded when a vote is called."""

    round_number: int
    action: GameEventType = GameEventType.CALL_VOTE
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class VoteEvent:
    """Event recorded when a player casts a vote."""

    round_number: int
    voter: str
    suspect: str
    action: GameEventType = GameEventType.VOTE
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "voter": self.voter,
            "suspect": self.suspect,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class VoteNoMajorityEvent:
    """Event recorded when voting results in no clear majority."""

    round_number: int
    vote_counts: Dict[str, int]
    action: GameEventType = GameEventType.VOTE_NO_MAJORITY
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "vote_counts": self.vote_counts,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class VoteMajorityEvent:
    """Event recorded when voting results in a clear majority."""

    round_number: int
    accused: str
    votes: int
    was_spy: bool
    action: GameEventType = GameEventType.VOTE_MAJORITY
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "accused": self.accused,
            "votes": self.votes,
            "was_spy": self.was_spy,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class NoVotesEvent:
    """Event recorded when no votes are cast during voting phase."""

    round_number: int
    action: GameEventType = GameEventType.NO_VOTES
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class SkipTurnEvent:
    """Event recorded when a turn is skipped."""

    round_number: int
    action: GameEventType = GameEventType.SKIP_TURN
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class TimeUpEvent:
    """Event recorded when game time runs out."""

    round_number: int
    action: GameEventType = GameEventType.TIME_UP
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class VoteFinalNoMajorityEvent:
    """Event recorded when final voting results end in no majority."""

    round_number: int
    vote_counts: Dict[str, int]
    action: GameEventType = GameEventType.VOTE_FINAL_NO_MAJORITY
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass(frozen=True)
class SurrenderEvent:
    """Event recorded when a player surrenders."""

    round_number: int
    surrendering_player: str
    is_spy_surrendering: bool
    winner: str
    action: GameEventType = GameEventType.SURRENDER
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action.value,
            "surrendering_player": self.surrendering_player,
            "is_spy_surrendering": self.is_spy_surrendering,
            "winner": self.winner,
            "round": self.round_number,
            "timestamp": self.timestamp.isoformat(),
        }


BaseGameEvent = Union[
    GameStartEvent,
    ReassignQuestionerEvent,
    QuestionPhaseStartEvent,
    AskQuestionEvent,
    AnswerQuestionEvent,
    SpyGuessAttemptEvent,
    SpyGuessLocationEvent,
    CallVoteEvent,
    VoteEvent,
    VoteNoMajorityEvent,
    VoteMajorityEvent,
    NoVotesEvent,
    SkipTurnEvent,
    TimeUpEvent,
    VoteFinalNoMajorityEvent,
    SurrenderEvent,
]
