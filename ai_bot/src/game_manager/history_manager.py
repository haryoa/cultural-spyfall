"""Game history tracking and context management."""

import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class GameEvent:
    """Represents a single game event in history."""

    timestamp: datetime
    event_type: str
    player_id: Optional[str]
    player_name: str
    target_id: Optional[str] = None
    target_name: Optional[str] = None
    content: str = ""
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class HistoryManager:
    """Manages game history and provides context for LLM inference."""

    def __init__(self, max_events: int = 100, context_window_turns: int = 10):
        """Initialize history manager.

        Args:
            max_events: Maximum number of events to keep in memory
            context_window_turns: Default number of turns to include in context
        """
        self.max_events = max_events
        self.context_window_turns = context_window_turns
        self.events: deque[GameEvent] = deque(maxlen=max_events)
        self.players: Dict[str, Dict[str, Any]] = {}
        self.game_info: Dict[str, Any] = {}

    def add_event(
        self,
        event_type: str,
        player_id: Optional[str],
        player_name: str,
        content: str = "",
        target_id: Optional[str] = None,
        target_name: Optional[str] = None,
        **metadata,
    ):
        """Add a new event to history.

        Args:
            event_type: Type of event (question_asked, question_answered, etc.)
            player_id: ID of the player who performed the action
            player_name: Name of the player
            content: Content of the event (question text, answer text, etc.)
            target_id: ID of target player (for questions, votes)
            target_name: Name of target player
            **metadata: Additional event metadata
        """
        event = GameEvent(
            timestamp=datetime.now(),
            event_type=event_type,
            player_id=player_id,
            player_name=player_name,
            target_id=target_id,
            target_name=target_name,
            content=content,
            metadata=metadata,
        )

        self.events.append(event)
        logger.debug(f"Added event: {event_type} by {player_name}")

    def update_player_info(self, player_id: str, **info):
        """Update player information.

        Args:
            player_id: Player ID
            **info: Player information to update
        """
        if player_id not in self.players:
            self.players[player_id] = {}

        self.players[player_id].update(info)

    def update_game_info(self, **info):
        """Update game information.

        Args:
            **info: Game information to update
        """
        self.game_info.update(info)

    def get_conversation_history(
        self, max_turns: Optional[int] = None, max_tokens: Optional[int] = None
    ) -> str:
        """Get formatted conversation history for LLM context.

        Args:
            max_turns: Maximum number of turns to include
            max_tokens: Maximum tokens (approximate) to include

        Returns:
            Formatted conversation history
        """
        if max_turns is None:
            max_turns = self.context_window_turns

        relevant_events = [
            e
            for e in self.events
            if e.event_type
            in [
                "question_asked",
                "question_answered",
                "vote_called",
                "vote_cast",
                "votes_tallied",
                "structured_votes_tallied",
                "spy_guessed",
                "game_started",
                "player_joined",
            ]
        ]

        recent_events = list(relevant_events)[-max_turns:]

        conversation = ["=== GAME HISTORY ==="]

        if self.game_info:
            conversation.append(f"Game Phase: {self.game_info.get('phase', 'unknown')}")
            conversation.append(f"Round: {self.game_info.get('round', 1)}")
            conversation.append("")

        if self.players:
            conversation.append("=== PLAYERS ===")
            for player_id, info in self.players.items():
                name = info.get("name", "Unknown")
                user_type = info.get("user_type", "unknown")
                conversation.append(f"- {name} ({user_type})")
            conversation.append("")

        conversation.append("=== CONVERSATION ===")
        for event in recent_events:
            conversation.append(self._format_event(event))

        result = "\n".join(conversation)

        if max_tokens and len(result) > max_tokens * 4:
            target_length = max_tokens * 4
            while len(result) > target_length and recent_events:
                recent_events.pop(0)
                conversation = conversation[:3] + ["=== CONVERSATION ==="]
                for event in recent_events:
                    conversation.append(self._format_event(event))
                result = "\n".join(conversation)

        return result

    def _format_event(self, event: GameEvent) -> str:
        """Format a single event for display.

        Args:
            event: Event to format

        Returns:
            Formatted event string
        """
        timestamp = event.timestamp.strftime("%H:%M:%S")

        if event.event_type == "question_asked":
            return f'[{timestamp}] {event.player_name} asks {event.target_name}: "{event.content}"'

        elif event.event_type == "question_answered":
            return f'[{timestamp}] {event.player_name} answers: "{event.content}"'

        elif event.event_type == "vote_called":
            return f"[{timestamp}] {event.player_name} calls vote against {event.target_name}"

        elif event.event_type == "vote_cast":
            vote = event.metadata.get("vote", "ABSTAIN")
            return f"[{timestamp}] {event.player_name} votes {vote}"

        elif event.event_type == "votes_tallied":
            return f"[{timestamp}] {event.content}"

        elif event.event_type == "structured_votes_tallied":
            return f"[{timestamp}] {event.content}"

        elif event.event_type == "spy_guessed":
            return (
                f'[{timestamp}] {event.player_name} guesses entity: "{event.content}"'
            )

        elif event.event_type == "game_started":
            return f"[{timestamp}] Game started! Round {event.metadata.get('round', 1)}"

        elif event.event_type == "player_joined":
            user_type = event.metadata.get("user_type", "unknown")
            return f"[{timestamp}] {event.player_name} joined ({user_type})"

        else:
            return f"[{timestamp}] {event.event_type}: {event.player_name} - {event.content}"

    def get_player_behavior_analysis(self, player_id: str) -> Dict[str, Any]:
        """Analyze a specific player's behavior patterns.

        Args:
            player_id: Player to analyze

        Returns:
            Analysis of player behavior
        """
        player_events = [e for e in self.events if e.player_id == player_id]

        analysis = {
            "total_actions": len(player_events),
            "questions_asked": len(
                [e for e in player_events if e.event_type == "question_asked"]
            ),
            "questions_answered": len(
                [e for e in player_events if e.event_type == "question_answered"]
            ),
            "votes_cast": len(
                [e for e in player_events if e.event_type == "vote_cast"]
            ),
            "votes_called": len(
                [e for e in player_events if e.event_type == "vote_called"]
            ),
            "response_patterns": [],
            "suspicion_indicators": [],
        }

        answers = [e for e in player_events if e.event_type == "question_answered"]
        if answers:
            avg_length = sum(len(e.content) for e in answers) / len(answers)
            analysis["avg_answer_length"] = avg_length

            vague_keywords = [
                "maybe",
                "sometimes",
                "depends",
                "could be",
                "might",
                "possibly",
            ]
            vague_count = sum(
                1
                for e in answers
                if any(word in e.content.lower() for word in vague_keywords)
            )
            analysis["vague_response_ratio"] = (
                vague_count / len(answers) if answers else 0
            )

        questions = [e for e in player_events if e.event_type == "question_asked"]
        if questions:
            specific_keywords = ["here", "this place", "usually", "typically", "always"]
            specific_count = sum(
                1
                for e in questions
                if any(word in e.content.lower() for word in specific_keywords)
            )
            analysis["specific_question_ratio"] = (
                specific_count / len(questions) if questions else 0
            )

        return analysis

    def get_context_for_decision(self, decision_type: str, **kwargs) -> str:
        """Get contextual information for a specific decision type.

        Args:
            decision_type: Type of decision (vote_analysis, question_target, etc.)
            **kwargs: Additional context parameters

        Returns:
            Formatted context string
        """
        context_parts = [self.get_conversation_history()]

        if decision_type == "vote_analysis":
            accused_id = kwargs.get("accused_id")
            if accused_id:
                behavior = self.get_player_behavior_analysis(accused_id)
                context_parts.append(f"\n=== ACCUSED PLAYER ANALYSIS ===")
                context_parts.append(f"Questions asked: {behavior['questions_asked']}")
                context_parts.append(
                    f"Questions answered: {behavior['questions_answered']}"
                )
                context_parts.append(
                    f"Average answer length: {behavior.get('avg_answer_length', 0):.1f}"
                )
                context_parts.append(
                    f"Vague response ratio: {behavior.get('vague_response_ratio', 0):.2f}"
                )
                context_parts.append(
                    f"Specific question ratio: {behavior.get('specific_question_ratio', 0):.2f}"
                )

        elif decision_type == "question_target":
            context_parts.append(f"\n=== PLAYER BEHAVIOR SUMMARY ===")
            for player_id, info in self.players.items():
                if player_id != kwargs.get("current_player_id"):
                    behavior = self.get_player_behavior_analysis(player_id)
                    name = info.get("name", "Unknown")
                    context_parts.append(
                        f"{name}: {behavior['questions_answered']} answers, "
                        f"vague ratio: {behavior.get('vague_response_ratio', 0):.2f}"
                    )

        return "\n".join(context_parts)

    def clear_history(self):
        """Clear all history and reset."""
        self.events.clear()
        self.players.clear()
        self.game_info.clear()
        logger.info("Game history cleared")

    def get_recent_events(
        self, event_types: List[str], count: int = 5
    ) -> List[GameEvent]:
        """Get recent events of specific types.

        Args:
            event_types: List of event types to filter
            count: Maximum number of events to return

        Returns:
            List of recent matching events
        """
        matching_events = [e for e in self.events if e.event_type in event_types]
        return list(matching_events)[-count:]
