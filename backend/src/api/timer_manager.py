"""Timer manager for game phase timers.

This module handles phase-based timers for SpyFall games and broadcasts
timer events through WebSocket connections.
"""

import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Dict, Optional

from src.api.event_manager import EventMessageBroadcastManager
from src.api.main_utils import tally_votes_for_game
from src.api.websocket_manager import websocket_manager
from src.game.structured_state_manager import StructuredGamePhase

logger = logging.getLogger(__name__)


class GameTimerManager:
    """Manages timers for game phases with WebSocket broadcasting."""

    def __init__(self):
        """Initialize the timer manager."""
        self.active_timers: Dict[str, asyncio.Task] = {}
        self.timer_locks: Dict[str, asyncio.Lock] = {}
        self.event_broadcast_manager = EventMessageBroadcastManager(websocket_manager)

        self.test_mode = os.getenv("SPYFALL_TEST_MODE", "false").lower() == "true"

        from src.config.game_config import game_config

        if self.test_mode:
            logger.info("⚡ Timer Manager: TEST MODE - Using fast timers from config")
            self.default_durations = game_config.get_all_timer_durations(test_mode=True)
        else:
            logger.info(
                "⏰ Timer Manager: NORMAL MODE - Using standard timers from config"
            )
            self.default_durations = game_config.get_all_timer_durations(
                test_mode=False
            )

        logger.info(f"Timer durations loaded: {self.default_durations}")

    async def start_phase_timer(
        self, game_id: str, phase: StructuredGamePhase, duration: Optional[int] = None
    ):
        """Start a timer for a specific game phase.

        Args:
            game_id: The game ID
            phase: The phase name
            duration: Timer duration in seconds (uses default if None)
        """

        phase_value = phase.value
        await self.cancel_timer(game_id)

        from src.api.game_manager import game_manager

        await game_manager.cancel_ai_tasks(game_id)

        if duration is None:
            duration = self.default_durations.get(phase_value, 60)

        task_name = f"Timer-{game_id}-{phase_value}"
        logger.debug(
            f"[TIMER] Starting new timer for game {game_id}: {phase_value} phase, {duration}s (task: {task_name})"
        )
        timer_task = asyncio.create_task(
            self._run_timer(game_id, phase, duration), name=task_name
        )
        self.active_timers[game_id] = timer_task
        logger.debug(f"[TIMER] Timer task created and stored for game {game_id}")

    async def cancel_timer(self, game_id: str):
        """Cancel the active timer for a game.

        Args:
            game_id: The game ID
        """
        if game_id in self.active_timers:
            task = self.active_timers[game_id]
            task_name = task.get_name()
            logger.debug(
                f"[TIMER] Requesting cancellation for game {game_id}: {task_name}"
            )
            task.cancel()

            try:
                await asyncio.wait_for(task, timeout=0.1)
                logger.debug(
                    f"[TIMER] Successfully cancelled timer for game {game_id}: {task_name}"
                )
            except asyncio.CancelledError:
                logger.debug(
                    f"[TIMER] Timer cancelled (CancelledError) for game {game_id}: {task_name}"
                )
            except asyncio.TimeoutError:
                logger.debug(
                    f"[TIMER] WARNING: Timer cancellation timed out for game {game_id}: {task_name}"
                )

            if game_id in self.active_timers:
                del self.active_timers[game_id]
                logger.debug(f"[TIMER] Cleaned up timer reference for game {game_id}")

            await websocket_manager.broadcast_to_game(
                game_id, {"type": "timer_cancelled", "game_id": game_id}
            )
        else:
            logger.debug(f"[TIMER] No active timer to cancel for game {game_id}")

    async def _run_timer(self, game_id: str, phase: StructuredGamePhase, duration: int):
        """Run a timer with periodic updates.

        Args:
            game_id: The game ID
            phase: The phase name
            duration: Timer duration in seconds
        """

        current_task = asyncio.current_task()

        start_time = datetime.now()
        end_time = start_time + timedelta(seconds=duration)

        timer_event = {
            "game_id": game_id,
            "phase": phase.value,
            "duration": duration,
            "end_time": end_time.isoformat(),
        }

        await self.event_broadcast_manager.timer_start(**timer_event)

        if duration >= 120:
            warnings = [60, 30, 10]
        elif duration >= 60:
            warnings = [30, 10]
        else:
            warnings = [10]

        warnings_sent = set()

        try:
            while datetime.now() < end_time:
                # race condition check - has phase changed?
                from src.api.game_manager import game_manager

                game = game_manager.get_game(game_id)
                game_state = game.get_game_state()

                if game_state is None:
                    raise Exception(f"Game state not found for game {game_id}")

                if game_state.phase != phase:
                    return

                if (
                    phase == StructuredGamePhase.ACCUSATION_VOTE
                    or phase == StructuredGamePhase.FINAL_VOTE
                ):
                    from src.api.main_utils import check_vote_is_done

                    try:
                        game = game_manager.get_game(game_id)
                        game_state = game.get_game_state()
                        if game_state:
                            vote_check = await check_vote_is_done(
                                game=game,
                                game_id=game_id,
                                current_phase=phase.value,
                                timer_manager=self,
                                event_broadcast_manager=self.event_broadcast_manager,
                            )
                            if vote_check is not None:
                                logger.debug(
                                    "[TIMER VOTE] All votes in - auto-tallying now!"
                                )
                                return
                    except Exception as e:
                        logger.warning(f"[TIMER VOTE] Error checking votes: {e}")

                remaining = (end_time - datetime.now()).total_seconds()

                for warning in warnings:
                    if (
                        remaining <= warning
                        and warning not in warnings_sent
                        and remaining > warning - 2
                    ):
                        await EventMessageBroadcastManager(
                            websocket_manager
                        ).timer_warning(
                            game_id=game_id,
                            phase=phase.value,
                            time_left=int(remaining),
                        )
                        warnings_sent.add(warning)

                await asyncio.sleep(1)

            try:
                from src.api.game_manager import game_manager

                game = game_manager.get_game(game_id)
                game_state = game.get_game_state()

                if game_state and game_state.phase != phase:
                    logger.debug(
                        f"[TIMER] Skipping expiration for {phase} - phase is now {game_state.phase.value}"
                    )
                    return
            except Exception as e:
                logger.warning(f"[TIMER] Error checking game phase at expiration: {e}")

            await EventMessageBroadcastManager(websocket_manager).timer_end(
                game_id=game_id,
                phase=phase.value,
            )

            await self._handle_timeout(game_id, phase)

        except asyncio.CancelledError:
            pass
        finally:
            # (avoid deleting a new timer that was started by _handle_timeout)
            if (
                game_id in self.active_timers
                and self.active_timers[game_id] == current_task
            ):
                del self.active_timers[game_id]
                logger.debug(
                    f"[TIMER] Cleaned up timer reference in finally block for game {game_id}"
                )

    async def _handle_timeout(self, game_id: str, phase: StructuredGamePhase):
        """Handle what happens when a timer expires.

        Args:
            game_id: The game ID
            phase: The phase that timed out
        """
        from src.api.game_manager import game_manager

        try:
            game = game_manager.get_game(game_id)
            game_state = game.get_game_state()

            # Check if the game phase has already changed (race condition prevention)

            if game_state and game_state.phase != phase:
                logger.debug(
                    f"[TIMER] Skipping timeout for {phase} - phase already changed to {game_state.phase.value}"
                )
                return

            logger.debug(
                f"[TIMER TIMEOUT] Handling timeout for game {game_id}, phase {phase}"
            )

            if (
                phase == StructuredGamePhase.SPY_GUESS_DECISION
                or phase == StructuredGamePhase.FINAL_SPY_GUESS
            ):
                game.handle_spy_guess_timeout()
                updated_state = game.get_game_state()
                if updated_state is None:
                    raise Exception(
                        f"Game state not found after spy guess timeout for game {game_id}"
                    )
                new_phase = updated_state.phase

                await self.event_broadcast_manager.timeout_spy_guess(
                    game_id=game_id,
                    phase=phase.value,
                    permissions=game.get_permissions_info(),
                )

                await self.start_phase_timer(game_id, new_phase, None)

            elif (
                phase == StructuredGamePhase.ROUND_ROBIN_QUESTION
                or phase == StructuredGamePhase.FREE_QUESTION
            ):
                if game_state and game_state.phase.value != phase:
                    logger.info(
                        f"[TIMER] player_question timeout cancelled - phase changed to {game_state.phase.value}"
                    )
                    return

                game.skip_to_next_turn()
                updated_state = game.get_game_state()
                if updated_state is None:
                    raise Exception(
                        f"Game state not found after question timeout for game {game_id}"
                    )
                new_phase = updated_state.phase

                await self.event_broadcast_manager.timeout_question(
                    game_id=game_id,
                    phase=phase.value,
                    permissions=game.get_permissions_info(),
                )

                await self.start_phase_timer(game_id, new_phase, None)

            elif (
                phase == StructuredGamePhase.ROUND_ROBIN_ANSWER
                or phase == StructuredGamePhase.FREE_ANSWER
            ):
                game.handle_answer_timeout()
                updated_state = game.get_game_state()
                if updated_state is None:
                    raise Exception(
                        f"Game state not found after answer timeout for game {game_id}"
                    )
                new_phase = updated_state.phase

                await self.event_broadcast_manager.timeout_answer(
                    game_id=game_id,
                    phase=new_phase.value,
                    permissions=game.get_permissions_info(),
                )

                await self.start_phase_timer(game_id, new_phase, None)

            elif (
                phase == StructuredGamePhase.FINAL_VOTE
                or phase == StructuredGamePhase.ACCUSATION_VOTE
            ):
                result = await tally_votes_for_game(
                    game=game,
                    game_id=game_id,
                    current_phase=phase.value,
                    timer_manager=self,
                    event_broadcast_manager=self.event_broadcast_manager,
                )

                if result.get("winner"):
                    await self.cancel_timer(game_id)
                else:
                    updated_state = game.get_game_state()
                    if updated_state:
                        await self.start_phase_timer(game_id, updated_state.phase, None)

        except Exception as e:
            logger.debug(
                f"Error handling timeout for game {game_id}, phase {phase}: {e}"
            )

            await websocket_manager.broadcast_to_game(
                game_id,
                {
                    "type": "timeout_error",
                    "game_id": game_id,
                    "phase": phase,
                    "error": str(e),
                },
            )

    def get_timer_info(self, game_id: str) -> Optional[dict]:
        """Get information about the active timer for a game.

        Args:
            game_id: The game ID

        Returns:
            Timer information or None if no active timer
        """
        if game_id not in self.active_timers:
            return None

        return {
            "game_id": game_id,
            "has_active_timer": True,
            "timer_task_done": self.active_timers[game_id].done(),
        }

    def list_active_timers(self) -> list:
        """List all games with active timers.

        Returns:
            List of game IDs with active timers
        """
        return list(self.active_timers.keys())

    async def cleanup_finished_timers(self):
        """Clean up completed timer tasks."""
        finished_games = [
            game_id for game_id, task in self.active_timers.items() if task.done()
        ]

        for game_id in finished_games:
            del self.active_timers[game_id]


timer_manager = GameTimerManager()
