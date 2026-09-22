"""AI Game Manager for handling game logic and AI decisions."""

import asyncio
import logging
import os
from typing import Any, Dict, List, Optional

import yaml
from config import Config

from src.api_client.backend_client import BackendClient
from src.api_client.websocket_client import WebSocketClient
from src.game_manager.history_manager import HistoryManager
from src.llm.openai_client import LLMClient
from src.utils.game_logger import game_logger

logger = logging.getLogger(__name__)


class AIGameManager:
    """Manages AI player behavior and game state."""

    def __init__(self):
        """Initialize the AI game manager."""
        self.backend_client = BackendClient()
        self.websocket_client = WebSocketClient(event_handler=self.handle_game_event)

        self.history_manager = HistoryManager()
        self.llm_client = LLMClient(
            history_manager=self.history_manager, backend_client=self.backend_client
        )

        self.prompts_file_override: Optional[str] = None
        self.game_history_dir_override: Optional[str] = None
        self.logs_dir_override: Optional[str] = None

        self.game_id: Optional[str] = None
        self.player_id: Optional[str] = None
        self.player_name = Config.AI_PLAYER_NAME
        self.first_ai_player_id: Optional[str] = None
        self.game_state: Dict[str, Any] = {}
        self.player_info: Dict[str, Any] = {}
        self._generated_player_names: set[str] = set()

        # Track processed events to avoid duplicates
        self.processed_events: set = set()

        # Track pending operations to prevent duplicates
        self.pending_question_generation: set = set()
        self.pending_spy_guess: set = set()
        self.pending_vote_phase: set = set()

        self.auto_play = Config.AUTO_PLAY
        self.confidence_threshold = Config.CONFIDENCE_THRESHOLD

        self.pending_question: Optional[Dict[str, Any]] = None
        self.pending_vote: Optional[Dict[str, Any]] = None

        self.ui_callback: Optional[callable] = None

        self.autorun_callback: Optional[callable] = None

    def set_ui_callback(self, callback: callable):
        """Set callback for UI updates."""
        self.ui_callback = callback

    async def start(self):
        """Start the game manager."""
        await self.backend_client.start()
        logger.info("AI Game Manager started")

    async def stop(self):
        """Stop the game manager."""
        await self.websocket_client.disconnect()
        await self.backend_client.close()
        logger.info("AI Game Manager stopped")

    async def create_game(
        self, game_id: Optional[str] = None, num_ai_players: int = 3
    ) -> str:
        """Create a new AI-only game with AI players.

        Args:
            game_id: Optional custom game ID
            num_ai_players: Number of AI players to add (3-8, all players are AI)

        Returns:
            Game ID
        """
        try:
            import uuid

            if num_ai_players == 0:
                num_ai_players = 3
            if num_ai_players > 8:
                num_ai_players = 8

            ai_types = list(self.llm_client.router.llm_configs)
            first_ai_type = ai_types[0]

            self._generated_player_names.clear()
            random_id = str(uuid.uuid4())[:8]
            first_player_id = f"{first_ai_type}_{random_id}"
            first_player_name = self._get_ai_personality_name(first_ai_type)

            response = await self.backend_client.create_game(
                first_player_id,
                game_id,
                game_mode="structured",
                creator_name=first_player_name,
            )
            created_game_id = response.get("game_id")

            logger.info(f"🎮 CREATE_GAME response: {response}")
            logger.info(f"🎮 Created game ID from backend: {created_game_id}")
            logger.info(f"🎮 Requested game ID (if any): {game_id}")

            if created_game_id:
                self.game_id = created_game_id
                self.player_id = None
                self.first_ai_player_id = first_player_id

                logger.info(f"🎮 Set self.game_id = {self.game_id}")

                await self.websocket_client.connect(
                    created_game_id, f"observer_{self.player_name}"
                )

                logger.info(
                    f"Created game with first AI player: {first_player_name} (ID: {first_player_id})"
                )

                remaining_players = num_ai_players - 1
                if remaining_players > 0:
                    logger.info(
                        f"🎮 About to add {remaining_players} more AI players to game {self.game_id}"
                    )
                    await self.add_ai_players(created_game_id, remaining_players)

                await asyncio.sleep(0.5)

                await self.update_game_state()

                self._notify_ui(
                    "game_created",
                    {"game_id": created_game_id, "ai_players": num_ai_players},
                )

                return created_game_id
            else:
                raise Exception("Failed to create game")

        except Exception as e:
            logger.error(f"Failed to create game: {e}")
            raise

    async def create_game_with_types(
        self, ai_types: List[str], game_id: Optional[str] = None
    ) -> str:
        """Create a new AI-only game with specific AI types.

        Args:
            ai_types: List of specific AI types to add
            game_id: Optional custom game ID

        Returns:
            Game ID
        """
        try:
            import uuid

            if not ai_types:
                raise Exception("Must specify at least one AI type")

            first_ai_type = ai_types[0]

            self._generated_player_names.clear()
            random_id = str(uuid.uuid4())[:8]
            first_player_id = f"{first_ai_type}_{random_id}"
            first_player_name = self._get_ai_personality_name(first_ai_type)

            response = await self.backend_client.create_game(
                first_player_id,
                game_id,
                game_mode="structured",
                creator_name=first_player_name,
            )
            created_game_id = response.get("game_id")

            if created_game_id:
                self.game_id = created_game_id
                self.player_id = None
                self.first_ai_player_id = first_player_id

                await self.websocket_client.connect(
                    created_game_id, f"observer_{self.player_name}"
                )

                logger.info(
                    f"Created game with first AI player: {first_player_name} (ID: {first_player_id})"
                )

                for ai_type in ai_types[1:]:
                    await self.add_single_ai_player(ai_type)

                await asyncio.sleep(0.5)

                await self.update_game_state()

                self._notify_ui(
                    "game_created", {"game_id": created_game_id, "ai_types": ai_types}
                )

                return created_game_id
            else:
                raise Exception("Failed to create game")

        except Exception as e:
            logger.error(f"Failed to create game with types: {e}")
            raise

    async def join_game(self, game_id: str) -> bool:
        """Join an existing game.

        Args:
            game_id: Game ID to join

        Returns:
            True if successful
        """
        try:
            self.player_id = f"ai_bot_{self.player_name}"

            response = await self.backend_client.add_player(
                game_id,
                self.player_id,
                self.player_name,
                "slack_user",
            )

            if response.get("player_id"):
                self.game_id = game_id

                await self.websocket_client.connect(game_id, self.player_id)

                await self.update_game_state()

                self._notify_ui(
                    "joined_game", {"game_id": game_id, "player_id": self.player_id}
                )
                return True
            else:
                raise Exception("Failed to join game")

        except Exception as e:
            logger.error(f"Failed to join game {game_id}: {e}")
            raise

    async def join_game_with_ai_players(self, game_id: str, ai_types: List[str]) -> str:
        """Join an existing game as observer and add AI players.

        This is useful when a game is created externally (e.g., from Discord bot)
        and you want to populate it with AI players.

        Args:
            game_id: Game ID to join
            ai_types: List of AI types to add to the game

        Returns:
            Game ID
        """
        try:
            logger.info(f"Joining game {game_id} with AI players: {ai_types}")

            if not ai_types:
                raise Exception("Must specify at least one AI type")

            self.game_id = game_id
            self.player_id = None

            await self.websocket_client.connect(game_id, f"observer_{self.player_name}")
            logger.info(f"Connected to game {game_id} as observer")

            for ai_type in ai_types:
                await self.add_single_ai_player(ai_type)
                logger.info(f"Added {ai_type} AI player to game {game_id}")

            await asyncio.sleep(0.5)

            await self.update_game_state()

            self._notify_ui(
                "joined_game_with_ai",
                {"game_id": game_id, "ai_types": ai_types, "num_ai": len(ai_types)},
            )

            logger.info(
                f"Successfully joined game {game_id} with {len(ai_types)} AI players"
            )
            return game_id

        except Exception as e:
            logger.error(f"Failed to join game {game_id} with AI players: {e}")
            raise

    async def start_game(self):
        """Start the current game."""
        if not self.game_id:
            raise Exception("No game to start")

        try:
            await self.backend_client.start_game(self.game_id)
            logger.info(f"Started game {self.game_id}")

            await asyncio.sleep(1)

            await self.update_game_state()

            self._notify_ui("game_started", {"game_id": self.game_id})

        except Exception as e:
            logger.error(f"Failed to start game: {e}")
            raise

    async def update_game_state(self):
        """Update game state from backend."""
        if not self.game_id:
            return

        try:
            game_state = await self.backend_client.get_game_state(self.game_id)
            logger.info(
                f"Backend returned game state: players={len(game_state.get('players', []))}, phase={game_state.get('phase')}, spy_id={game_state.get('spy_id')}, location={game_state.get('location')}"
            )

            player_ids = [p.get("player_id") for p in game_state.get("players", [])]
            logger.info(f"Player IDs in game state: {player_ids}")

            self.game_state = game_state

            if self.player_id:
                player_info = await self.backend_client.get_player_info(
                    self.game_id, self.player_id
                )
                self.player_info = player_info
            else:
                self.player_info = {"role": "admin", "entity": "observing"}

            self._notify_ui(
                "game_state_updated",
                {"game_state": game_state, "player_info": self.player_info},
            )

        except Exception as e:
            logger.error(f"Failed to update game state: {e}")

    async def handle_game_event(self, event_data: Dict[str, Any]):
        """Handle incoming game events from WebSocket.

        Args:
            event_data: Event data from WebSocket
        """
        try:
            event_type = event_data.get("type")
            logger.info(f"🎮 Received event: {event_type}")

            self._notify_ui("game_event", event_data)

            await self.update_game_state()

            if event_type == "question_asked":
                logger.info("🔥 Handling question_asked event")
                await self._handle_question_asked(event_data)
            elif event_type in ["timer_start", "timer_warning"]:
                logger.info(f"🔥 Handling {event_type} event")
                await self._handle_timer_start(event_data)
            elif event_type == "game_started":
                logger.info("🔥 Handling game_started event")
                await self._handle_game_started(event_data)
            elif event_type == "question_answered":
                logger.info("📝 Handling question_answered event")
                await self._handle_question_answered(event_data)
            elif event_type == "vote_cast":
                logger.info("📝 Handling vote_cast event")
                await self._handle_vote_cast(event_data)
            elif event_type == "structured_votes_tallied":
                logger.info("🔥 Handling structured_votes_tallied event")
                await self._handle_structured_votes_tallied(event_data)
            elif event_type == "game_ended":
                logger.info("🔥 Handling game_ended event")
                await self._handle_game_ended(event_data)
            elif event_type == "spy_skip_guess":
                logger.info("📝 Handling spy skip guess event")
                await self._handle_spy_skip_guess(event_data)
            elif event_type == "player_joined":
                logger.info("📝 Handling player_joined event")
                await self._handle_player_joined(event_data)
            elif event_type == "player_left":
                logger.info("📝 Handling player_left event")
                await self._handle_player_left(event_data)
            elif event_type == "vote_no_majority":
                logger.info("🔥 Handling vote_no_majority event")
                await self._handle_vote_no_majority(event_data)
            elif event_type == "spy_made_guess":
                logger.info("📝 Handling spy_made_guess event")
                await self._handle_spy_made_guess(event_data)
            elif event_type == "surrender":
                logger.info("📝 Handling surrender event")
                await self._handle_surrender(event_data)

            elif event_type in [
                "timer_warning",
                "timer_cancelled",
                "timer_end",
                "timeout_question",
                "timeout_answer",
                "timeout_spy_guess",
                "timeout_vote",
                "spy_timeout",
                "auto_skip_turn",
                "auto_vote_tally",
            ]:
                logger.info(f"ℹ️ Informational event: {event_type}")

            else:
                logger.info(f"⚠️ Unhandled event type: {event_type}")

        except Exception as e:
            logger.error(f"Error handling game event: {e}", exc_info=True)

    async def _handle_spy_made_guess(self, event_data: Dict[str, Any]):
        """Handle when the spy makes a guess."""
        self._notify_ui("spy_made_guess", event_data)

    async def _handle_surrender(self, event_data: Dict[str, Any]):
        """Handle when a player surrenders."""
        surrendering_player_name = event_data.get("surrendering_player_name", "Unknown")
        surrendering_player_id = event_data.get("surrendering_player_id", "Unknown")
        is_spy_surrendering = event_data.get("is_spy_surrendering", False)
        winner = event_data.get("winner", "Unknown")
        message = event_data.get("message", "")

        logger.info(
            f"🏳️ Player surrendered: {surrendering_player_name} (ID: {surrendering_player_id})"
        )
        logger.info(f"🏳️ Was spy: {is_spy_surrendering}, Winner: {winner}")
        logger.info(f"🏳️ Message: {message}")

        self._notify_ui("surrender", event_data)

    async def _handle_vote_no_majority(self, event_data: Dict[str, Any]):
        """Handle when a vote results in no majority."""
        logger.info("Vote resulted in no majority")
        self._notify_ui("vote_no_majority", event_data)

        permissions = event_data.get("permissions", {})
        allowed_questioners = permissions.get("allowed_actions", {}).get(
            "ask_question", []
        )
        logger.info(
            f"Players allowed to ask questions (from embedded permissions): {allowed_questioners}"
        )
        logger.info(f"Current cycle is {event_data.get('cycle')}")

        for player_id in allowed_questioners:
            if self._is_ai_player(player_id):
                logger.info(f"AI player {player_id} should ask question for new cycle")
                await self._auto_ask_question_for_ai_player(player_id)
                break

    async def _handle_question_asked(self, event_data: Dict[str, Any]):
        """Handle when a question is asked."""

        question = event_data.get("question_text")
        questioner_id = event_data.get("questioner_id")

        permissions = event_data.get("permissions", {})
        allowed_answerers = permissions.get("allowed_actions", {}).get(
            "answer_question", []
        )
        logger.info(
            f"Players allowed to answer (from embedded permissions): {allowed_answerers}"
        )

        for player_id in allowed_answerers:
            if self._is_ai_player(player_id):
                logger.info(f"AI player {player_id} should answer question: {question}")
                await self._auto_answer_for_ai_player(
                    player_id, question, questioner_id
                )
                break

    async def _handle_timer_start(self, event_data: Dict[str, Any]):
        """Handle timer start/update events."""
        phase = event_data.get("phase")
        duration = event_data.get("duration", -1)

        logger.info(f"Timer started for phase '{phase}' with duration {duration}s")
        self._notify_ui("timer_started", event_data)

    async def _handle_game_started(self, event_data: Dict[str, Any]):
        """Handle game start event."""

        new_game_id = event_data.get("game_id")
        if new_game_id:
            old_game_id = self.game_id
            self.game_id = new_game_id
            logger.info(
                f"🎮 Starting new game: {self.game_id} (previous: {old_game_id})"
            )

        if self.llm_client and self.llm_client.history_manager:
            self.llm_client.history_manager.clear_history()
            logger.info("🧹 Cleared local conversation history for new game")

        # Clear processed events to avoid duplicates from previous games
        self.processed_events.clear()
        logger.debug("🧹 Cleared processed events for new game")

        if self.llm_client and self.game_id:
            self.llm_client.start_new_game(self.game_id)
            logger.info(f"🎯 LLM client now tracking game: {self.game_id}")

        if self.game_id:
            log_file = game_logger.start_game_logging(self.game_id)
            logger.info(f"📋 Started game-specific logging: {log_file}")

        await self.update_game_state()

        players = self.game_state.get("players", [])
        num_players = len(players)
        spy_id = self.game_state.get("spy_id")
        location = self.game_state.get("location", "Unknown")

        logger.info(f"Game started! Admin observing {num_players} AI players")
        logger.info(f"Location: {location}")
        if spy_id:
            spy_name = f"Player {spy_id}"
            for player in players:
                if player.get("player_id") == spy_id:
                    spy_name = player.get("name", spy_id)
                    break
            logger.info(f"Spy: {spy_name} (ID: {spy_id})")

        permissions = event_data.get("permissions", {})
        allowed_questioners = permissions.get("allowed_actions", {}).get(
            "ask_question", []
        )
        logger.info(
            f"Players allowed to ask questions (from embedded permissions): {allowed_questioners}"
        )

        for player_id in allowed_questioners:
            if self._is_ai_player(player_id):
                logger.info(f"AI player {player_id} should ask first question")
                await self._auto_ask_question_for_ai_player(player_id)
                break

        self._notify_ui("current_situation", self.game_state)

    async def _handle_question_answered(self, event_data: Dict[str, Any]):
        """Handle when a question is answered."""

        self._notify_ui("question_answered", event_data)

        permissions = event_data.get("permissions", {})
        current_phase = self.game_state.get("phase", "")

        if current_phase == "spy_guess_decision" or current_phase == "final_spy_guess":
            logger.info("Next phase is spy_guess_decision")
            await self._handle_ai_spy_guess_decision()
            return

        else:
            logger.info("Next phase is question_answered")
            answerer = event_data.get("answerer_name") or event_data.get("answerer")

            answer = event_data.get("answer_text") or event_data.get("answer")

            allowed_answerer = permissions.get("allowed_actions", {}).get(
                "answer_question", None
            )
            allowed_answerer = allowed_answerer[0] if allowed_answerer else None
            allowed_questioner = permissions.get("allowed_actions", {}).get(
                "ask_question", None
            )
            allowed_questioner = allowed_questioner[0] if allowed_questioner else None

            if self._is_ai_player(allowed_questioner):
                logger.info(f"AI player {allowed_questioner} should ask next question")
                await self._auto_ask_question_for_ai_player(
                    allowed_questioner, allowed_answerer
                )

                event_id = f"answer_{answerer}_{hash(answer)}_{hash(str(event_data.get('timestamp', '')))}"

                if event_id in self.processed_events:
                    logger.debug(
                        f"Skipping duplicate question_answered event from {answerer}"
                    )
                    return

                self.processed_events.add(event_id)
                logger.info(f"Question answered by L:{answerer}: {answer}")

    async def _handle_vote_cast(self, event_data: Dict[str, Any]):
        """Handle when a vote is cast."""
        self._notify_ui("vote_cast", event_data)

        voter_name = event_data.get("voter_name")
        target_name = event_data.get("target_name")

        if target_name == "SKIP":
            vote_str = "SKIP"
        else:
            vote_str = f"VOTE FOR {target_name}"

        logger.info(f"🗳️ {voter_name} voted: {vote_str}")

    async def _handle_structured_votes_tallied(self, event_data: Dict[str, Any]):
        """Handle when structured votes are tallied."""

        result = event_data.get("results") or event_data.get("result", {})
        vote_breakdown = event_data.get("vote_breakdown", {})

        logger.info(f"Structured votes tallied! Result: {result}")
        logger.info(f"Vote breakdown: {vote_breakdown}")

        await self.update_game_state()
        self._notify_ui("structured_votes_tallied", event_data)

    async def _handle_game_ended(self, event_data: Dict[str, Any]):
        """Handle when game ends."""
        winner = event_data.get("winning_team")
        reason = event_data.get("reason")
        recap = event_data.get("recap")

        logger.info(f"🎮 Game ended! Winner: {winner}, Reason: {reason}")

        await self.update_game_state()

        backend_history = None
        backend_recap = recap

        if self.game_id:
            try:
                history_data = await self.backend_client.get_game_history(self.game_id)
                backend_history = history_data.get("events", [])
                logger.info(
                    f"📚 Fetched {len(backend_history)} events from backend history"
                )

                if not backend_recap:
                    try:
                        backend_recap = await self.backend_client.get_round_recap(
                            self.game_id
                        )
                        logger.info("📝 Fetched recap from backend")
                    except Exception as e:
                        logger.warning(f"Could not fetch recap from backend: {e}")

            except Exception as e:
                logger.error(f"❌ Failed to fetch backend history: {e}")
                logger.info("📚 Falling back to local history")

        enhanced_event_data = event_data.copy()
        if backend_history is not None:
            enhanced_event_data["backend_history"] = backend_history
        if backend_recap:
            enhanced_event_data["backend_recap"] = backend_recap

        if self.llm_client:
            await self.llm_client.end_game_session(enhanced_event_data)
            logger.info(
                "✅ Game history saved with backend data and cleared for next game"
            )

        game_logger.end_game_logging()
        logger.info("📋 Ended game-specific logging")

        old_game_id = self.game_id
        self.game_id = self.game_id
        logger.info(f"🧹 Cleared game tracking (was: {old_game_id})")

        self._notify_ui(
            "game_ended",
            {
                "winner": winner,
                "reason": reason,
                "game_state": self.game_state,
                "backend_history": backend_history,
                "backend_recap": backend_recap,
            },
        )

        if self.autorun_callback:
            try:
                logger.info("🤖 Triggering autorun callback")
                self.autorun_callback(enhanced_event_data)
            except Exception as e:
                logger.error(f"Autorun callback error: {e}")

    async def _handle_spy_skip_guess(self, event_data: Dict[str, Any]):
        """Handle when spy skips guessing."""
        logger.info("Spy skipped entity guess")
        self._notify_ui("spy_skip_guess", event_data)

        await self.update_game_state()

        if self.game_state and self.game_state.get("phase") in [
            "accusation_vote",
            "final_vote",
        ]:
            logger.info(
                "Entering voting phase after spy skipped guess - triggering AI votes"
            )
            await self._auto_vote_for_all_ai_players_structured()

    async def _handle_player_joined(self, event_data: Dict[str, Any]):
        """Handle when a player joins."""
        player_name = event_data.get("player_name") or event_data.get("name")
        player_id = event_data.get("player_id")

        logger.info(f"Player joined: {player_name} (ID: {player_id})")

        await self.update_game_state()
        self._notify_ui("player_joined", event_data)

    async def _handle_player_left(self, event_data: Dict[str, Any]):
        """Handle when a player leaves."""
        player_id = event_data.get("player_id")
        logger.warning(f"⚠️ PLAYER_LEFT EVENT RECEIVED - Player ID: {player_id}")
        logger.warning(f"⚠️ Event data: {event_data}")

        is_ai = self._is_ai_player(player_id)
        logger.warning(f"⚠️ Is AI player: {is_ai}")

        await self.update_game_state()
        self._notify_ui("player_left", event_data)

    async def _auto_ask_question(self):
        """Automatically ask a question using AI."""
        try:
            players = self.game_state.get("players", [])
            available_targets = [p for p in players if p.get("id") != self.player_id]

            if not available_targets:
                logger.warning("No available targets for question")
                return

            target = available_targets[0]

            question = await self.llm_client.generate_question(
                self.game_state, self.player_info, target
            )

            await self.ask_question(target["id"], question)

        except Exception as e:
            logger.error(f"Failed to auto-ask question: {e}")

    async def _auto_answer_question(self):
        """Automatically answer a question using AI."""
        if not self.pending_question:
            return

        try:
            question = self.pending_question["question"]
            questioner_info = {"name": self.pending_question["questioner"]}

            answer = await self.llm_client.generate_answer(
                self.game_state, self.player_info, question, questioner_info
            )

            await self.answer_question(answer)
            self.pending_question = None

        except Exception as e:
            logger.error(f"Failed to auto-answer question: {e}")

    async def _auto_cast_vote(self):
        """Automatically cast a vote using AI analysis."""
        if not self.pending_vote:
            return

        try:
            analysis = await self.llm_client.analyze_game_state(
                self.game_state,
                self.player_info,
                f"Voting on {self.pending_vote['accused']}",
            )

            confidence = analysis.get("confidence", 0.5)
            recommendation = analysis.get("recommendation", "vote_no")

            if confidence > self.confidence_threshold:
                vote = "YES" if "yes" in recommendation.lower() else "NO"
            else:
                vote = "NO"

            await self.cast_vote(vote)
            self.pending_vote = None

        except Exception as e:
            logger.error(f"Failed to auto-cast vote: {e}")

    async def ask_question(self, target_id: str, question: str):
        """Ask a question to another player."""
        if not self.game_id or not self.player_id:
            raise Exception("Not in a game")

        try:
            await self.backend_client.ask_question(
                self.game_id, self.player_id, target_id, question
            )
            logger.info(f"Asked question to {target_id}: {question}")
        except Exception as e:
            logger.error(f"Failed to ask question: {e}")
            raise

    async def answer_question(self, answer: str):
        """Answer the pending question."""
        if not self.game_id or not self.player_id:
            raise Exception("Not in a game")

        try:
            await self.backend_client.answer_question(
                self.game_id, self.player_id, answer
            )
            logger.info(f"Answered: {answer}")
        except Exception as e:
            logger.error(f"Failed to answer question: {e}")
            raise

    async def guess_location(self, location: str):
        """Make a location guess (spy only)."""
        if not self.game_id or not self.player_id:
            raise Exception("Not in a game")

        try:
            await self.backend_client.spy_guess_location(
                self.game_id, self.player_id, location
            )
            logger.info(f"Guessed location: {location}")
        except Exception as e:
            logger.error(f"Failed to guess location: {e}")
            raise

    def _notify_ui(self, event_type: str, data: Any):
        """Notify UI of events."""
        if self.ui_callback:
            try:
                self.ui_callback(event_type, data)
            except Exception as e:
                logger.error(f"UI callback error: {e}")

    @property
    def is_in_game(self) -> bool:
        """Check if currently managing a game."""
        return self.game_id is not None

    @property
    def current_phase(self) -> str:
        """Get current game phase."""
        return self.game_state.get("phase", "unknown")

    @property
    def my_role(self) -> str:
        """Get admin role."""
        return "Admin/Observer"

    @property
    def my_location(self) -> str:
        """Get admin location."""
        if self.game_state and self.game_state.get("location"):
            return str(self.game_state.get("location"))
        return "Unknown"

    async def add_ai_players(self, game_id: str, num_players: int):
        """Add multiple AI players to the game.

        Args:
            game_id: Game ID to add players to
            num_players: Number of AI players to add
        """
        import uuid

        logger.info(
            f"🎮 add_ai_players called with game_id={game_id}, num_players={num_players}"
        )
        logger.info(f"🎮 Current self.game_id={self.game_id}")

        ai_types = list(self.llm_client.router.llm_configs)

        current_game_state = await self.backend_client.get_game_state(game_id)
        current_player_count = current_game_state.get("num_players", 0)

        logger.info(f"🎮 Current player count from backend: {current_player_count}")

        max_additional = min(num_players, 8 - current_player_count)

        logger.info(f"🎮 Will add {max_additional} players")

        for i in range(max_additional):
            try:
                ai_type = ai_types[i % len(ai_types)]

                random_id = str(uuid.uuid4())[:8]
                player_id = f"{ai_type}_{random_id}"

                ai_name = self._get_ai_personality_name(ai_type)

                logger.info(
                    f"🎮 Adding player {i + 1}/{max_additional}: {ai_name} ({player_id}) to game {game_id}"
                )

                response = await self.backend_client.add_player(
                    game_id, player_id, ai_name, "slack_user"
                )
                logger.info(f"🎮 add_player response: {response}")
                logger.info(f"Added AI player: {ai_name} (ID: {player_id})")

            except Exception as e:
                logger.error(f"Failed to add AI player {i + 1}: {e}")
                break

        logger.info(
            f"🎮 Finished adding players, self.game_id is still: {self.game_id}"
        )

        await self.update_game_state()

    async def add_single_ai_player(
        self, ai_type: str = "gemma12b", name: Optional[str] = None
    ):
        """Add a single AI player to the current game.

        Args:
            ai_type: Type of AI player (matches LLM routing config)
            name: Optional AI name, auto-generated if not provided
        """
        if not self.game_id:
            raise Exception("Not in a game")

        try:
            import uuid

            if not name:
                personality = self._get_ai_personality_name(ai_type)
                name = f"{personality}"

            random_id = str(uuid.uuid4())[:8]
            player_id = f"{ai_type}_{random_id}"

            response = await self.backend_client.add_player(
                self.game_id,
                player_id,
                name,
                "slack_user",
            )

            logger.info(f"Backend add_player response: {response}")

            if response.get("player_id"):
                logger.info(f"Player {player_id} added successfully to backend")
            else:
                logger.error(f"Backend failed to add player: {response}")

            await asyncio.sleep(1.0)

            for i in range(3):
                await self.update_game_state()
                current_players = (
                    self.game_state.get("players", []) if self.game_state else []
                )
                logger.info(
                    f"Sync attempt {i + 1}: {len(current_players)} players in game state"
                )
                if current_players:
                    for p in current_players:
                        logger.info(
                            f"  Player: {p.get('name')} (ID: {p.get('player_id')})"
                        )
                    break
                await asyncio.sleep(0.5)

            logger.info(f"Added AI player: {name} (ID: {player_id}, type: {ai_type})")
            return response

        except Exception as e:
            logger.error(f"Failed to add AI player: {e}")
            raise

    async def get_game_info(self) -> Optional[Dict[str, Any]]:
        """Get current game information including players and status."""
        if not self.game_id:
            return None

        try:
            return await self.backend_client.get_game_state(self.game_id)
        except Exception as e:
            logger.error(f"Failed to get game info: {e}")
            return None

    def _load_ai_config(self) -> Dict[str, Any]:
        """Load AI configuration from YAML file."""
        try:
            yaml_path = os.path.join(
                os.path.dirname(__file__), "..", "..", "config", "models.yaml"
            )
            with open(yaml_path, "r") as file:
                return yaml.safe_load(file)
        except Exception as e:
            logger.error(f"Failed to load AI config: {e}")
            return {}

    def _get_ai_personality_name(self, ai_type: str) -> str:
        """Return a neutral player label without cultural or model-specific cues."""
        import random
        import string

        used_names = self._generated_player_names | {
            player.get("name") for player in self.game_state.get("players", [])
        }
        available_names = [
            f"Player {first}{second}"
            for first in string.ascii_uppercase
            for second in string.ascii_uppercase
            if f"Player {first}{second}" not in used_names
        ]
        name = random.choice(available_names)
        self._generated_player_names.add(name)
        return name

    def _is_ai_player(self, player_id: str) -> bool:
        """Check if a player ID belongs to an AI player."""
        if not player_id:
            return False

        is_ai = "_" in player_id
        return is_ai

    def _get_player_model(self, player_id: str) -> str | None:
        """Get the designated model for an AI player.

        Args:
            player_id: Player ID in format "model_type_randomid"

        Returns:
            Model name to use for this player (e.g., "gemma12b", "llama8b", "qwen8b")
        """
        if not player_id or "_" not in player_id:
            return None

        parts = player_id.split("_")

        available_models = set(self.llm_client.router.llm_configs.keys())

        # Try progressively longer prefixes, starting from the longest possible

        for i in range(len(parts) - 1, 0, -1):
            candidate = "_".join(parts[:i])
            if candidate in available_models:
                ai_type = candidate
                logger.info(f"🎯 Player {player_id} matched model: {ai_type}")
                return ai_type

        ai_type = parts[0]
        logger.info(f"🎯 Player {player_id} using fallback model: {ai_type}")
        return ai_type

    async def _auto_answer_for_ai_player(
        self, target_id: str, question: str, questioner_id: str
    ):
        """Generate and submit an answer for an AI player using LLM."""
        try:
            await asyncio.sleep(2)

            ai_model = self._get_player_model(target_id)

            if ai_model is None:
                return

            target_player = self._get_player_by_id(target_id)
            if not target_player:
                logger.error(f"Could not find player {target_id}")
                return

            spy_id = self.game_state.get("spy_id")
            is_spy = spy_id == target_id
            role = "spy" if is_spy else "civilian"

            location = "Unknown"
            if not is_spy:
                location = self.game_state.get("location")
                if not location:
                    logger.warning(
                        f"No location in game_state! State keys: {self.game_state.keys()}"
                    )
                    logger.warning(f"Full game_state: {self.game_state}")
                    location = "Unknown"

            logger.info(
                f"AI {target_id} answering question - Role: {role}, Location: {location}, Is Spy: {is_spy}, Spy ID: {spy_id}"
            )
            logger.info(f"🎯 Using model: {ai_model}")

            player_info = {
                "id": target_id,
                "name": target_player.get("name", "AI Player"),
                "role": role,
                "entity": location,
            }

            questioner_info = self._get_player_by_id(questioner_id) or {
                "name": "Player"
            }

            answer = await self.llm_client.generate_answer(
                game_state=self.game_state,
                player_info=player_info,
                question=question,
                questioner=questioner_info,
                custom_model=ai_model,
            )

            await self.backend_client.answer_question(self.game_id, target_id, answer)
            logger.info(f"AI player {target_id} answered using {ai_model}: {answer}")

        except Exception as e:
            logger.error(f"Failed to auto-answer for AI player {target_id}: {e}")

            logger.warning(
                f"AI player {target_id} cannot generate answer - surrendering game!"
            )
            try:
                await self.backend_client.surrender(self.game_id, target_id)
                logger.info(
                    f"AI player {target_id} surrendered due to answer generation failure"
                )
            except Exception as surrender_error:
                logger.error(f"Failed to surrender for {target_id}: {surrender_error}")

    def _get_player_id_by_name(self, player_name: str) -> Optional[str]:
        """Resolve an exact current player ID or display name returned by an LLM."""

        if not self.game_state or not isinstance(player_name, str):
            return None

        player_name = player_name.strip()
        if not player_name:
            return None

        players = self.game_state.get("players", [])
        for player in players:
            if player.get("player_id") == player_name:
                return player_name
        for player in players:
            if player.get("name") == player_name:
                return player.get("player_id")
        return None

    async def _auto_ask_question_for_ai_player(
        self, questioner_id: str, target_id: Optional[str] = None
    ):
        """Generate and ask a question for an AI player using LLM."""
        try:
            # Check if we're already generating a question for this player to prevent duplicates
            if questioner_id in self.pending_question_generation:
                logger.warning(
                    f"⚠️ Question generation already in progress for {questioner_id}, skipping duplicate"
                )
                return

            # Mark as pending to prevent duplicates
            self.pending_question_generation.add(questioner_id)

            logger.info(f"Starting question generation for AI player: {questioner_id}")

            logger.info(f"AI player {questioner_id} is thinking...")
            await asyncio.sleep(3)

            players = self.game_state.get("players", [])
            available_targets = [
                p for p in players if p.get("player_id") != questioner_id
            ]

            if not available_targets:
                logger.warning(f"No available targets for AI player {questioner_id}")
                return

            ai_model = self._get_player_model(questioner_id)

            questioner_player = self._get_player_by_id(questioner_id)
            if not questioner_player:
                logger.error(f"Could not find questioner {questioner_id}")
                return

            spy_id = self.game_state.get("spy_id")
            is_spy = spy_id == questioner_id
            role = "spy" if is_spy else "civilian"

            logger.info(f"🎯 Using model: {ai_model}")

            player_info = {
                "id": questioner_id,
                "name": questioner_player.get("name", "AI Player"),
                "role": role,
                "entity": (
                    self.game_state.get("location", "Unknown")
                    if not is_spy
                    else "Unknown"
                ),
            }

            question, targeted_player_name = await self.llm_client.generate_question(
                game_state=self.game_state,
                player_info=player_info,
                custom_model=ai_model,
                target_id=target_id,
            )

            target_id = self._get_player_id_by_name(targeted_player_name)
            if not target_id:
                logger.error(
                    f"Could not find target player ID for name: {targeted_player_name}"
                )

                logger.warning(
                    f"AI player {questioner_id} cannot find target player - surrendering game!"
                )
                try:
                    await self.backend_client.surrender(self.game_id, questioner_id)
                    logger.info(
                        f"AI player {questioner_id} surrendered due to target parsing failure"
                    )
                except Exception as surrender_error:
                    logger.error(
                        f"Failed to surrender for {questioner_id}: {surrender_error}"
                    )
                return
            targeted_player_name = self._get_player_by_id(target_id)["name"]
            await self.backend_client.ask_question(
                self.game_id, questioner_id, target_id, question
            )
            logger.info(
                f"AI player {questioner_id} asked {target_id} using {ai_model}: {question}"
            )

            self.history_manager.add_event(
                event_type="question_asked",
                player_id=questioner_id,
                player_name=questioner_player.get("name", "AI Player"),
                target_id=target_id,
                target_name=targeted_player_name,
                content=question,
            )

        except Exception as e:
            logger.error(
                f"Failed to auto-ask question for AI player {questioner_id}: {e}"
            )

            logger.warning(
                f"AI player {questioner_id} cannot generate question - surrendering game!"
            )
            try:
                await self.backend_client.surrender(self.game_id, questioner_id)
                logger.info(
                    f"AI player {questioner_id} surrendered due to question generation failure"
                )
            except Exception as surrender_error:
                logger.error(
                    f"Failed to surrender for {questioner_id}: {surrender_error}"
                )
        finally:
            self.pending_question_generation.discard(questioner_id)

    async def _wait_for_voting_phase(
        self, max_attempts: int = 10, delay: float = 0.5
    ) -> bool:
        """Wait for the backend to be in voting phase before attempting to vote.

        Args:
            max_attempts: Maximum number of attempts to check phase
            delay: Delay between attempts in seconds

        Returns:
            True if voting phase detected, False if timeout
        """
        for attempt in range(max_attempts):
            try:
                await self.update_game_state()

                current_phase = (
                    self.game_state.get("phase") if self.game_state else None
                )
                if current_phase in ["accusation_vote", "final_vote"]:
                    logger.info(
                        f"✅ Voting phase confirmed (attempt {attempt + 1}): {current_phase}"
                    )

                    await asyncio.sleep(0.5)
                    return True

                logger.info(
                    f"⏳ Waiting for voting phase (attempt {attempt + 1}): current phase = {current_phase}"
                )
                await asyncio.sleep(delay)

            except Exception as e:
                logger.error(f"Error checking voting phase: {e}")
                await asyncio.sleep(delay)

        logger.warning(
            f"⏰ Timeout waiting for voting phase after {max_attempts} attempts"
        )
        return False

    async def _cast_vote_with_retry(
        self,
        game_id: str,
        voter_id: str,
        target_id: Optional[str],
        voter_name: str,
        target_name: str,
        max_retries: int = 3,
    ) -> None:
        """Cast a structured vote with retry logic for race condition handling.

        Args:
            game_id: Game ID
            voter_id: Player ID casting vote
            target_id: Target player ID (None for skip)
            voter_name: Voter display name for logging
            target_name: Target display name for logging
            max_retries: Maximum retry attempts
        """
        for attempt in range(max_retries):
            try:
                await self.backend_client.cast_structured_vote(
                    game_id, voter_id, target_id
                )
                return

            except Exception as e:
                error_msg = str(e)
                if "Not in voting phase" in error_msg and attempt < max_retries - 1:
                    # Race condition - wait and retry
                    wait_time = (attempt + 1) * 0.5
                    logger.warning(
                        f"🔄 {voter_name} vote failed (not in voting phase), retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})"
                    )
                    await asyncio.sleep(wait_time)
                    continue
                else:
                    logger.error(
                        f"❌ {voter_name} vote failed after {attempt + 1} attempts: {error_msg}"
                    )
                    raise e

    async def _auto_vote_for_all_ai_players_structured(self):
        """Handle structured voting for all AI players - executes in parallel.

        STRUCTURED EDITION - each player votes for someone or skips.
        """
        vote_phase_key = f"structured_vote_{self.game_id}"
        try:
            # Check if vote is already in progress to prevent duplicates
            if vote_phase_key in self.pending_vote_phase:
                logger.warning(
                    f"⚠️ Structured vote already in progress for game {self.game_id}, skipping duplicate"
                )
                return

            # Mark as pending to prevent duplicates
            self.pending_vote_phase.add(vote_phase_key)

            if not await self._wait_for_voting_phase():
                logger.error("❌ Timeout waiting for voting phase - skipping AI voting")
                return

            players = self.game_state.get("players", [])
            ai_players = [
                p for p in players if self._is_ai_player(p.get("player_id", ""))
            ]
            spy_id = self.game_state.get("spy_id")

            vote_tasks = []
            for player in ai_players:
                player_id = player.get("player_id")

                vote_tasks.append(
                    self._cast_single_ai_structured_vote(player=player, spy_id=spy_id)
                )

            if vote_tasks:
                logger.info(
                    f"🗳️ Starting parallel structured voting for {len(vote_tasks)} AI players..."
                )
                results = await asyncio.gather(*vote_tasks, return_exceptions=True)

                for i, result in enumerate(results):
                    if isinstance(result, Exception):
                        logger.error(
                            f"❌ Structured vote task {i} failed with exception: {result}"
                        )

                logger.info(
                    "✅ Parallel structured voting completed for all AI players"
                )

        except Exception as e:
            logger.error(f"Failed to handle AI structured voting: {e}")
        finally:
            self.pending_vote_phase.discard(vote_phase_key)

    async def _cast_single_ai_structured_vote(
        self, player: Dict[str, Any], spy_id: Optional[str]
    ):
        """Cast a single AI player's structured vote - STRUCTURED EDITION.

        In structured edition, each player chooses who to vote for (or skip).
        """
        player_id = player.get("player_id")

        try:
            ai_model = self._get_player_model(player_id)
            logger.info(
                f"🎯 Player {player_id} structured voting using model: {ai_model}"
            )

            is_spy = player_id == spy_id

            player_info = {
                "id": player_id,
                "name": player.get("name", "AI Player"),
                "role": "spy" if is_spy else "civilian",
                "entity": (
                    "Unknown" if is_spy else self.game_state.get("location", "Unknown")
                ),
            }

            logger.info(f"AI player {player_id} analyzing who to vote for...")

            vote_analysis = await self.llm_client._generate_vote_initiation(
                game_state=self.game_state,
                player_info=player_info,
                custom_model=ai_model,
            )

            should_vote = vote_analysis.get("should_call_vote", False)
            target_id = vote_analysis.get("target_player_id")
            target_name = vote_analysis.get("target_player_name", "Unknown")
            confidence = vote_analysis.get("confidence", 0.0)
            reasoning = vote_analysis.get("reasoning", "No reasoning provided")

            if (
                should_vote
                and target_name
                and target_name != "Unknown"
                and not target_id
            ):
                target_id = self._get_player_id_by_name(target_name)
                if target_id:
                    logger.info(
                        f"🔄 Converted target name '{target_name}' to ID: {target_id}"
                    )
                else:
                    logger.warning(
                        f"⚠️ Could not find player ID for name: '{target_name}'"
                    )

            player_name = player.get("name", f"AI Player {player_id}")

            if should_vote and target_id:
                logger.info(
                    f"🗳️ {player_name} voting for {target_name} (confidence: {confidence})"
                )
                logger.info(f"🧠 Reasoning: {reasoning}")

                if self.game_id:
                    await self._cast_vote_with_retry(
                        self.game_id, player_id, target_id, player_name, target_name
                    )
                    logger.info(f"✅ {player_name} voted for {target_name}")
            else:
                logger.info(f"⏭️ {player_name} skipping vote (confidence: {confidence})")
                logger.info(f"📝 Reasoning: {reasoning}")

                if self.game_id:
                    await self._cast_vote_with_retry(
                        self.game_id, player_id, None, player_name, "SKIP"
                    )
                    logger.info(f"✅ {player_name} skipped vote")

        except Exception as e:
            player_name = player.get("name", f"AI Player {player_id}")
            logger.error(f"Failed to cast structured vote for {player_name}: {e}")

            logger.warning(f"AI player {player_name} cannot vote - surrendering game!")
            try:
                if self.game_id:
                    await self.backend_client.surrender(self.game_id, player_id)
                    logger.info(
                        f"AI player {player_name} surrendered due to voting failure"
                    )
            except Exception as surrender_error:
                logger.error(
                    f"Failed to surrender for {player_name}: {surrender_error}"
                )

    async def _handle_ai_spy_guess_decision(self):
        """Handle AI spy deciding whether to guess location."""
        try:
            if not self.game_state:
                logger.warning("No game_state in _handle_ai_spy_guess_decision")
                return

            spy_id = self.game_state.get("spy_id")
            logger.info(f"Spy guess decision check - spy_id: {spy_id}")

            if not spy_id:
                logger.warning("No spy_id in game_state")
                return

            is_ai = self._is_ai_player(spy_id)
            logger.info(f"Spy {spy_id} is AI player: {is_ai}")

            if not is_ai:
                logger.info(f"Spy {spy_id} is not an AI player, skipping auto guess")
                logger.info(
                    f"All players: {[p.get('player_id') for p in self.game_state.get('players', [])]}"
                )
                return

            # Check if we're already handling a guess for this spy to prevent duplicates
            if spy_id in self.pending_spy_guess:
                logger.warning(
                    f"⚠️ Spy guess already in progress for {spy_id}, skipping duplicate"
                )
                return

            # Mark as pending to prevent duplicates
            self.pending_spy_guess.add(spy_id)

            logger.info(f"AI spy {spy_id} is deciding whether to guess entity")

            spy_player = self._get_player_by_id(spy_id)
            if not spy_player:
                logger.error(f"Could not find spy player {spy_id}")
                return

            ai_model = self._get_player_model(spy_id)
            logger.info(f"🎯 Spy {spy_id} using model: {ai_model}")

            player_info = {
                "id": spy_id,
                "name": spy_player.get("name", "AI Spy"),
                "role": "spy",
                "entity": "Unknown",
            }

            try:
                guess_analysis = await self.llm_client.generate_entity_guess(
                    game_state=self.game_state,
                    player_info=player_info,
                    custom_model=ai_model,
                )

                should_guess = guess_analysis.get("should_guess", False)
                best_guess = guess_analysis.get("best_guess", "")
                confidence = guess_analysis.get("confidence", 0.0)
                reasoning = guess_analysis.get("reasoning", "No reasoning provided")

                logger.info(
                    f"Spy analysis: should_guess={should_guess}, confidence={confidence}, guess={best_guess}"
                )
                logger.info(f"🧠 Spy Guess Reasoning: {reasoning}")

                if should_guess and confidence >= 0.7 and best_guess:
                    logger.info(
                        f"✅ AI spy {spy_id} guessing entity: {best_guess} (confidence: {confidence})"
                    )
                    logger.info(f"📝 Full reasoning: {reasoning}")
                    logger.info(
                        f"🧠 Analysis: possible_entities={guess_analysis.get('possible_entities', [])}"
                    )

                    self._notify_ui(
                        "ai_decision",
                        {
                            "player_id": spy_id,
                            "decision_type": "spy_guess",
                            "decision": "guessing",
                            "entity": best_guess,
                            "confidence": confidence,
                            "reasoning": reasoning,
                        },
                    )

                    await self.backend_client.spy_guess_location(
                        self.game_id, spy_id, best_guess
                    )
                else:
                    logger.info(
                        f"⏭️ AI spy {spy_id} skipping guess (confidence: {confidence})"
                    )
                    logger.info(f"📝 Reasoning for skipping: {reasoning}")

                    self._notify_ui(
                        "ai_decision",
                        {
                            "player_id": spy_id,
                            "decision_type": "spy_guess",
                            "decision": "skipping",
                            "confidence": confidence,
                            "reasoning": reasoning,
                        },
                    )

                    await self.backend_client.skip_spy_guess(self.game_id, spy_id)

            except Exception as e:
                logger.error(f"Failed to analyze spy guess: {e}")

                logger.warning(
                    f"AI spy {spy_id} cannot analyze guess - surrendering game!"
                )
                try:
                    await self.backend_client.surrender(self.game_id, spy_id)
                    logger.info(
                        f"AI spy {spy_id} surrendered due to guess analysis failure"
                    )
                except Exception as surrender_error:
                    logger.error(
                        f"Failed to surrender for spy {spy_id}: {surrender_error}"
                    )

        except Exception as e:
            logger.error(f"Failed to handle AI spy guess: {e}")
        finally:
            self.pending_spy_guess.discard(spy_id)

    async def _handle_ai_vote_initiation(self):
        """Handle AI players deciding whether to initiate a vote using LLM analysis - executes in parallel."""
        try:
            if not self.game_state:
                return

            await asyncio.sleep(2)

            players = self.game_state.get("players", [])
            ai_players = [
                p for p in players if self._is_ai_player(p.get("player_id", ""))
            ]
            spy_id = self.game_state.get("spy_id")

            analysis_tasks = []
            for player in ai_players:
                player_id = player.get("player_id")

                is_spy = player_id == spy_id

                analysis_tasks.append(
                    self._analyze_vote_initiation_for_player(player, is_spy)
                )

            if analysis_tasks:
                logger.info(
                    f"🤔 Analyzing vote initiation for {len(analysis_tasks)} AI players in parallel..."
                )
                results = await asyncio.gather(*analysis_tasks, return_exceptions=True)

                for result in results:
                    if isinstance(result, dict) and result.get("should_call"):
                        player_id = result.get("player_id")
                        target_id = result.get("target_id")
                        target_name = result.get("target_name")
                        confidence = result.get("confidence", 0.0)
                        reasoning = result.get("reasoning", "")

                        logger.warning(
                            f"⚠️ AI player {player_id} wants to call vote but structured edition uses automatic voting phases"
                        )

                        break

        except Exception as e:
            logger.error(f"Failed to handle AI vote initiation: {e}")

    async def _analyze_vote_initiation_for_player(
        self, player: Dict[str, Any], is_spy: bool
    ) -> Dict[str, Any]:
        """Analyze whether a single AI player should initiate a vote (designed to run in parallel)."""
        player_id = player.get("player_id")

        try:
            player_info = {
                "id": player_id,
                "name": player.get("name", "AI Player"),
                "role": "spy" if is_spy else "civilian",
                "entity": (
                    "Unknown" if is_spy else self.game_state.get("location", "Unknown")
                ),
            }

            players = self.game_state.get("players", [])
            other_players = [p for p in players if p.get("player_id") != player_id]

            if not other_players:
                return {"should_call": False}

            ai_model = self._get_player_model(player_id)

            logger.info(f"AI player {player_id} analyzing whether to call vote...")
            logger.info(f"🎯 Using model: {ai_model}")
            vote_analysis = await self.llm_client._generate_vote_initiation(
                game_state=self.game_state,
                player_info=player_info,
                custom_model=ai_model,
            )

            should_call = vote_analysis.get("should_call_vote", False)
            target_id = vote_analysis.get("target_player_id")
            target_name = vote_analysis.get("target_player_name", "Unknown")
            confidence = vote_analysis.get("confidence", 0.0)
            reasoning = vote_analysis.get("reasoning", "No reasoning provided")
            evidence = vote_analysis.get("evidence", [])

            if (
                should_call
                and target_name
                and target_name != "Unknown"
                and not target_id
            ):
                target_id = self._get_player_id_by_name(target_name)
                if target_id:
                    logger.info(
                        f"🔄 Converted target name '{target_name}' to ID: {target_id}"
                    )
                else:
                    logger.warning(
                        f"⚠️ Could not find player ID for name: '{target_name}'"
                    )

            logger.info(
                f"📊 Vote initiation analysis for {player_id}: should_call={should_call}, target={target_name} ({target_id}), confidence={confidence}"
            )
            logger.info(f"🧠 Vote Initiation Reasoning: {reasoning}")
            if evidence:
                logger.info(f"🔍 Evidence: {', '.join(evidence)}")

            if should_call and target_id and confidence > 0.6:
                return {
                    "should_call": True,
                    "player_id": player_id,
                    "target_id": target_id,
                    "target_name": target_name,
                    "confidence": confidence,
                    "reasoning": reasoning,
                }
            else:
                logger.info(
                    f"⏭️ AI player {player_id} decided NOT to call vote (confidence: {confidence})"
                )
                logger.info(f"📝 Reasoning: {reasoning}")
                return {"should_call": False}

        except Exception as e:
            logger.error(f"Failed to analyze vote for AI player {player_id}: {e}")
            return {"should_call": False}

    def _get_player_by_id(self, player_id: str) -> Optional[Dict[str, Any]]:
        """Get player info by player ID."""
        if not self.game_state:
            return None

        players = self.game_state.get("players", [])
        for player in players:
            if player.get("player_id") == player_id:
                return player
        return None

    async def assign_spy(self, player_id: Optional[str], admin_key: str) -> None:
        """Admin command: Assign or clear spy assignment.

        Args:
            player_id: Player ID to assign as spy, or None to clear assignment
            admin_key: Admin authorization key
        """
        if not self.game_id:
            raise Exception("Not in a game")

        try:
            result = await self.backend_client.assign_spy(
                self.game_id, player_id, admin_key
            )
            logger.info(f"Spy assignment result: {result}")

            await self.update_game_state()

        except Exception as e:
            logger.error(f"Failed to assign spy: {e}")

            error_msg = str(e)
            if "403" in error_msg:
                raise Exception("Invalid admin key - check your authentication")
            elif "400" in error_msg:
                if "game has started" in error_msg.lower():
                    raise Exception("Cannot assign spy after game has started")
                elif "not found" in error_msg.lower():
                    raise Exception("Player not found in game")
                else:
                    raise Exception(f"Bad request: {error_msg}")
            elif "404" in error_msg:
                raise Exception("Game not found")
            else:
                raise

    async def assign_location(self, location: Optional[str], admin_key: str) -> None:
        """Admin command: Assign or clear location.

        Args:
            location: Location to assign, or None to clear assignment
            admin_key: Admin authorization key
        """
        if not self.game_id:
            raise Exception("Not in a game")

        try:
            result = await self.backend_client.assign_location(
                self.game_id, location, admin_key
            )
            logger.info(f"Location assignment result: {result}")

            await self.update_game_state()

        except Exception as e:
            logger.error(f"Failed to assign location: {e}")

            error_msg = str(e)
            if "403" in error_msg:
                raise Exception("Invalid admin key - check your authentication")
            elif "400" in error_msg:
                if "invalid location" in error_msg.lower():
                    raise Exception(
                        "Invalid location - check the list of valid locations"
                    )
                elif "voting" in error_msg.lower() or "spy guess" in error_msg.lower():
                    raise Exception(
                        "Cannot assign location during voting or spy guess phases"
                    )
                else:
                    raise Exception(f"Bad request: {error_msg}")
            elif "404" in error_msg:
                raise Exception("Game not found")
            else:
                raise
