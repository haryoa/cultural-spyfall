"""Game history manager for SpyFall.

This module provides a centralized way to manage game history events with
type safety, validation, and querying capabilities.
"""

from typing import Any, Dict, List, Optional, Type, TypeVar

from src.game.model.history import (
    AnswerQuestionEvent,
    AskQuestionEvent,
    BaseGameEvent,
    GameEventType,
    GameStartEvent,
    QuestionPhaseStartEvent,
    ReassignQuestionerEvent,
    SpyGuessAttemptEvent,
    SpyGuessLocationEvent,
    VoteEvent,
    VoteMajorityEvent,
    VoteNoMajorityEvent,
)

T = TypeVar("T", bound=BaseGameEvent)


class GameHistoryManager:
    """Manages game history events with type safety and querying capabilities.

    This class provides methods to add, retrieve, and filter game history events.
    It ensures type safety and prevents invalid history entries.

    Attributes:
        _events (List[BaseGameEvent]): List of game events in chronological order.
    """

    def __init__(self):
        """Initialize an empty history manager."""
        self._events: List[BaseGameEvent] = []

    def add_event(self, event: BaseGameEvent) -> None:
        """Add a new event to the history.

        Args:
            event (BaseGameEvent): The event to add to the history.

        Raises:
            TypeError: If the event is not a valid BaseGameEvent subclass.
        """
        if not isinstance(event, BaseGameEvent):
            raise TypeError(
                f"Event must be a BaseGameEvent subclass, got {type(event)}"
            )

        self._events.append(event)

    def get_all_events(self) -> List[BaseGameEvent]:
        """Get all history events in chronological order.

        Returns:
            List[BaseGameEvent]: All events in the history.
        """
        return self._events.copy()

    def get_events_by_type(self, event_type: Type[T]) -> List[T]:
        """Get all events of a specific type.

        Args:
            event_type (Type[T]): The type of events to retrieve.

        Returns:
            List[T]: All events of the specified type.
        """
        return [event for event in self._events if isinstance(event, event_type)]

    def get_events_by_round(self, round_number: int) -> List[BaseGameEvent]:
        """Get all events from a specific round.

        Args:
            round_number (int): The round number to filter by.

        Returns:
            List[BaseGameEvent]: All events from the specified round.
        """
        return [event for event in self._events if event.round_number == round_number]

    def get_events_by_action_type(
        self, action_type: GameEventType
    ) -> List[BaseGameEvent]:
        """Get all events of a specific action type.

        Args:
            action_type (GameEventType): The action type to filter by.

        Returns:
            List[BaseGameEvent]: All events with the specified action type.
        """
        return [event for event in self._events if event.action == action_type]

    def get_player_events(self, player_name: str) -> List[BaseGameEvent]:
        """Get all events involving a specific player.

        This method searches through all events to find those that mention
        the specified player in any role (questioner, answerer, voter, etc.).

        Args:
            player_name (str): The name of the player to search for.

        Returns:
            List[BaseGameEvent]: All events involving the specified player.
        """
        player_events = []

        for event in self._events:
            if (
                isinstance(event, GameStartEvent)
                and event.first_questioner == player_name
            ):
                player_events.append(event)
            elif (
                isinstance(event, ReassignQuestionerEvent)
                and event.new_questioner == player_name
            ):
                player_events.append(event)
            elif (
                isinstance(event, QuestionPhaseStartEvent)
                and event.questioner == player_name
            ):
                player_events.append(event)
            elif isinstance(event, AskQuestionEvent):
                if event.questioner == player_name or event.target == player_name:
                    player_events.append(event)
            elif (
                isinstance(event, AnswerQuestionEvent) and event.answerer == player_name
            ):
                player_events.append(event)
            elif isinstance(event, SpyGuessAttemptEvent) and event.spy == player_name:
                player_events.append(event)
            elif isinstance(event, SpyGuessLocationEvent) and event.spy == player_name:
                player_events.append(event)
            elif isinstance(event, VoteEvent):
                if event.voter == player_name or event.suspect == player_name:
                    player_events.append(event)
            elif isinstance(event, VoteNoMajorityEvent):
                if player_name in event.vote_counts:
                    player_events.append(event)
            elif isinstance(event, VoteMajorityEvent) and event.accused == player_name:
                player_events.append(event)

        return player_events

    def get_latest_event(self) -> Optional[BaseGameEvent]:
        """Get the most recent event.

        Returns:
            Optional[BaseGameEvent]: The latest event, or None if history is empty.
        """
        return self._events[-1] if self._events else None

    def get_event_count(self) -> int:
        """Get the total number of events in history.

        Returns:
            int: The number of events in the history.
        """
        return len(self._events)

    def get_event_count_by_type(self, event_type: Type[BaseGameEvent]) -> int:
        """Get the count of events of a specific type.

        Args:
            event_type (Type[BaseGameEvent]): The type of events to count.

        Returns:
            int: The number of events of the specified type.
        """
        return len(self.get_events_by_type(event_type))

    def to_dict_list(self) -> List[Dict[str, Any]]:
        """Convert all events to a list of dictionaries.

        This method is useful for serialization and maintaining backward
        compatibility with systems expecting dictionary-based history.

        Returns:
            List[Dict[str, Any]]: List of event dictionaries.
        """
        return [event.to_dict() for event in self._events]

    def clear_history(self) -> None:
        """Clear all events from the history.

        This method removes all events from the history. Use with caution.
        """
        self._events.clear()

    def get_game_summary(self) -> Dict[str, Any]:
        """Get a summary of the game based on history events.

        Returns:
            Dict[str, Any]: Summary information about the game.
        """
        if not self._events:
            return {"total_events": 0, "game_started": False}

        start_events = self.get_events_by_type(GameStartEvent)
        question_events = self.get_events_by_type(AskQuestionEvent)
        answer_events = self.get_events_by_type(AnswerQuestionEvent)
        vote_events = self.get_events_by_type(VoteEvent)

        latest_event = self.get_latest_event()
        latest_round = latest_event.round_number if latest_event else 0

        return {
            "total_events": len(self._events),
            "game_started": len(start_events) > 0,
            "questions_asked": len(question_events),
            "answers_given": len(answer_events),
            "votes_cast": len(vote_events),
            "current_round": latest_round,
            "latest_event_type": latest_event.action.value if latest_event else None,
        }
