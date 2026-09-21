"""Serialize and broadcast game events to connected clients."""

from enum import Enum
from typing import Dict

from src.api.websocket_manager import WebSocketManager


class EventBroadcastType(str, Enum):
    GAME_STARTED = "game_started"
    QUESTION_ANSWERED = "question_answered"
    QUESTION_ASKED = "question_asked"
    VOTE_CAST = "vote_cast"
    STRUCTURED_VOTES_TALLIED = "structured_votes_tallied"
    GAME_ENDED = "game_ended"
    VOTE_NO_MAJORITY = "vote_no_majority"
    SPY_MADE_GUESS = "spy_made_guess"
    SPY_SKIP_GUESS = "spy_skip_guess"
    SURRENDER = "surrender"
    TIMER_START = "timer_start"
    TIMER_WARNING = "timer_warning"
    TIMER_END = "timer_end"
    TIMEOUT_SPY_GUESS = "timeout_spy_guess"
    TIMEOUT_ANSWER = "timeout_answer"
    TIMEOUT_QUESTION = "timeout_question"
    TIMEOUT_VOTE = "timeout_vote"


class EventMessageBroadcastManager:
    def __init__(self, websocket_manager: WebSocketManager):
        self.websocket_manager = websocket_manager

    async def timeout_question(
        self,
        game_id: str,
        phase: str,
        permissions: Dict[str, any],
    ):
        """Broadcast a timeout question event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.TIMEOUT_QUESTION.value,
                "game_id": game_id,
                "phase": phase,
                "permissions": permissions,
            },
        )

    async def timeout_answer(
        self,
        game_id: str,
        phase: str,
        permissions: Dict[str, any],
    ):
        """Broadcast a timeout answer event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.TIMEOUT_ANSWER.value,
                "game_id": game_id,
                "phase": phase,
                "permissions": permissions,
            },
        )

    async def timeout_spy_guess(
        self,
        game_id: str,
        phase: str,
        permissions: Dict[str, any],
    ):
        """Broadcast a timeout spy guess event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.TIMEOUT_SPY_GUESS.value,
                "game_id": game_id,
                "phase": phase,
                "permissions": permissions,
            },
        )

    async def timer_end(
        self,
        game_id: str,
        phase: str,
    ):
        """Broadcast a timer end event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.TIMER_END.value,
                "game_id": game_id,
                "phase": phase,
            },
        )

    async def timer_warning(
        self,
        game_id: str,
        phase: str,
        time_left: int,
    ):
        """Broadcast a timer warning event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.TIMER_WARNING.value,
                "game_id": game_id,
                "phase": phase,
                "time_left": time_left,
            },
        )

    async def timer_start(
        self,
        game_id: str,
        phase: str,
        duration: int,
        end_time: str,
    ):
        """Broadcast a timer start event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.TIMER_START.value,
                "game_id": game_id,
                "phase": phase,
                "duration": duration,
                "end_time": end_time,
            },
        )

    async def spy_skip_guess(
        self,
        game_id: str,
        phase: str,
        cycle: int,
        permissions: Dict[str, any],
    ):
        """Broadcast a spy skipped guess event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.SPY_SKIP_GUESS.value,
                "game_id": game_id,
                "phase": phase,
                "cycle": cycle,
                "permissions": permissions,
            },
        )

    async def spy_made_guess(
        self,
        game_id: str,
        result: Dict[any, any],
        guess: str,
        correct_location: str | None = None,
    ):
        """Broadcast a spy guess event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.SPY_MADE_GUESS.value,
                "game_id": game_id,
                "result": result,
                "guess": guess,
                "correct_location": correct_location,
            },
        )

    async def game_started(
        self,
        game_id: str,
        num_rounds: int,
        first_questioner_id: str | None,
        first_questioner_name: str | None,
        phase: str,
        permissions: Dict[str, any],
    ):
        """Broadcast a game started event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.GAME_STARTED.value,
                "game_id": game_id,
                "round": num_rounds,
                "first_questioner_id": first_questioner_id,
                "first_questioner_name": first_questioner_name,
                "phase": phase,
                "permissions": permissions,
            },
        )

    async def vote_no_majority(
        self,
        game_id: str,
        phase: str,
        cycle: int,
        message: str,
        permissions: Dict[str, any],
    ):
        """Broadcast a vote no majority event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.VOTE_NO_MAJORITY.value,
                "game_id": game_id,
                "phase": phase,
                "cycle": cycle,
                "message": message,
                "permissions": permissions,
            },
        )

    async def game_ended(
        self,
        game_id: str,
        winning_team: str,
        spy_name: str,
        spy_id: str,
        location: str | None,
        reason: str | None,
        message: str | None,
        phase: str,
        recap: Dict[str, any] | None = None,
    ):
        """Broadcast a game ended event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.GAME_ENDED.value,
                "game_id": game_id,
                "winning_team": winning_team,
                "spy_name": spy_name,
                "spy_id": spy_id,
                "location": location,
                "reason": reason,
                "message": message,
                "phase": phase,
                "recap": recap,
            },
        )

    async def structured_votes_tallied(
        self,
        game_id: str,
        results: Dict[str, any],
        vote_breakdown: Dict[str, any],
        auto_tally: bool,
        phase: str,
        cycle: int | None,
    ):
        """Broadcast structured votes tallied event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.STRUCTURED_VOTES_TALLIED.value,
                "game_id": game_id,
                "results": results,
                "vote_breakdown": vote_breakdown,
                "auto_tally": auto_tally,
                "phase": phase,
                "cycle": cycle,
            },
        )

    async def vote_cast(
        self,
        game_id: str,
        voter_name: str,
        voter_id: str,
        target_name: str | None,
        target_id: str | None,
        phase: str | None,
        cycle: int | None,
    ):
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.VOTE_CAST.value,
                "game_id": game_id,
                "voter_id": voter_id,
                "target_id": target_id,
                "phase": phase,
                "voter_name": voter_name,
                "target_name": target_name if target_name else "SKIP",
                "cycle": cycle,
            },
        )

    async def question_answered(
        self,
        game_id: str,
        answerer_name: str,
        answerer_id: str,
        answer_text: str,
        phase: str,
        permissions: Dict[str, any],
    ):
        """Broadcast a question answered event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.QUESTION_ANSWERED.value,
                "game_id": game_id,
                "answerer_name": answerer_name,
                "answerer_id": answerer_id,
                "answer_text": answer_text,
                "phase": phase,
                "permissions": permissions,
            },
        )

    async def question_asked(
        self,
        game_id: str,
        questioner_name: str,
        questioner_id: str,
        target_name: str,
        target_id: str,
        question_text: str,
        phase: str,
        permissions: Dict[str, any],
    ):
        """Broadcast a question asked event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.QUESTION_ASKED.value,
                "game_id": game_id,
                "questioner_name": questioner_name,
                "questioner_id": questioner_id,
                "target_name": target_name,
                "target_id": target_id,
                "question_text": question_text,
                "phase": phase,
                "permissions": permissions,
            },
        )

    async def surrender(
        self,
        game_id: str,
        surrendering_player_name: str,
        surrendering_player_id: str,
        is_spy_surrendering: bool,
        winner: str,
        message: str,
    ):
        """Broadcast a surrender event to all connected clients in the game."""
        await self.websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": EventBroadcastType.SURRENDER.value,
                "game_id": game_id,
                "surrendering_player_name": surrendering_player_name,
                "surrendering_player_id": surrendering_player_id,
                "is_spy_surrendering": is_spy_surrendering,
                "winner": winner,
                "message": message,
            },
        )
