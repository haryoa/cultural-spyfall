"""Structured Edition SpyFall game state management.

This module provides the game state management for the new Structured Edition
of SpyFall with Round Robin phases, voting cycles, and structured gameplay.
"""

import logging

logger = logging.getLogger(__name__)

import random
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from src.exception import GameStateError, GameStatePlayerFullError
from src.game.history_manager import GameHistoryManager
from src.game.model.history import (
    AnswerQuestionEvent,
    AskQuestionEvent,
    GameStartEvent,
    SkipTurnEvent,
    SpyGuessLocationEvent,
    SurrenderEvent,
    TimeUpEvent,
    VoteEvent,
    VoteFinalNoMajorityEvent,
    VoteMajorityEvent,
)
from src.game.model.player import Player


class StructuredGamePhase(Enum):
    """Phases for Structured Edition SpyFall."""

    NOT_STARTED = "not_started"
    ROUND_ROBIN_QUESTION = "round_robin_question"
    ROUND_ROBIN_ANSWER = "round_robin_answer"
    FREE_QUESTION = "free_question"
    FREE_ANSWER = "free_answer"
    SPY_GUESS_DECISION = "spy_guess_decision"
    ACCUSATION_VOTE = "accusation_vote"
    FINAL_SPY_GUESS = "final_spy_guess"
    FINAL_VOTE = "final_vote"
    END_GAME = "end_game"


class StructuredSpyFallState:
    """State for Structured Edition SpyFall game."""

    def __init__(
        self,
        players: List[Player] | None = None,
        guesses: Optional[List[str]] = None,
        spy: Optional[Player] = None,
        target_guess: Optional[str] = None,
    ):
        """Initialize a new Structured SpyFall game state."""
        self.players = players if players is not None else []
        self.guesses = guesses if guesses is not None else []
        self.spy = spy if spy is not None else None
        self.target_guess = target_guess if target_guess is not None else None
        self._spy_guessed_correctly: bool = False

        self.round_active: bool = False
        self.num_rounds: int = 0

        self.admin_player: Optional[Player] = None
        self.round_scores: Dict[Player, int] = {}

        self.pre_assigned_spy: Optional[Player] = None
        self.pre_assigned_location: Optional[str] = None

        self.current_cycle: int = 0
        self.max_cycles: int = 5
        self.round_robin_turn: int = 0

        self.current_questioner: Optional[Player] = None
        self.expected_answerer: Optional[Player] = None

        self.votes: Dict[int, Dict[Player, Optional[Player]]] = {}
        self.vote_history: List[Dict[str, any]] = []

        self.phase: StructuredGamePhase = StructuredGamePhase.NOT_STARTED
        self.history_manager = GameHistoryManager()

    def add_player(self, player: Player):
        """Add a player to the game."""
        self.players.append(player)

        if self.admin_player is None:
            self.admin_player = player

    def remove_player(self, player: Player):
        """Remove a player from the game."""
        if player in self.players:
            self.players.remove(player)

        for cycle_votes in self.votes.values():
            if player in cycle_votes:
                del cycle_votes[player]

        if self.admin_player == player and self.players:
            self.admin_player = self.players[0]
        elif self.admin_player == player:
            self.admin_player = None

        if self.current_questioner == player and self.players:
            current_index = 0
            if len(self.players) > 0:
                self.current_questioner = self.players[current_index]
        elif self.current_questioner == player:
            self.current_questioner = None

    def set_admin(self, player: Player):
        """Set a player as the game admin."""
        if player in self.players:
            self.admin_player = player

    def is_admin(self, player: Player) -> bool:
        """Check if a player is the admin."""
        return self.admin_player == player

    def calculate_round_scores(self, winner: str, spy: Player) -> Dict[Player, int]:
        """Calculate scores for the current round based on game outcome.

        Args:
            winner: "spy" or "non_spies"
            spy: The spy player

        Returns:
            Dictionary mapping players to their scores for this round
        """
        scores = {}

        for player in self.players:
            if winner == "spy":
                if player == spy:
                    scores[player] = (
                        4
                        if hasattr(self, "_spy_guessed_correctly")
                        and self._spy_guessed_correctly
                        else 2
                    )
                else:
                    scores[player] = 0
            else:
                if player == spy:
                    scores[player] = 0
                else:
                    scores[player] = 2

        return scores

    def apply_scores(self, round_scores: Dict[Player, int]):
        """Apply round scores to players' total scores."""
        self.round_scores = round_scores
        for player, score in round_scores.items():
            player.total_score += score

    def num_players(self) -> int:
        """Get the number of players in the game."""
        return len(self.players)

    def is_spy(self, player: Player) -> bool:
        """Check if a player is the spy."""
        return self.spy == player

    def get_current_cycle_votes(self) -> Dict[Player, Optional[Player]]:
        """Get votes for the current cycle."""
        return self.votes.get(self.current_cycle, {})

    def cast_vote(self, voter: Player, target: Optional[Player]):
        """Cast a vote in the current cycle. Target can be None for SKIP."""
        if self.current_cycle not in self.votes:
            self.votes[self.current_cycle] = {}
        self.votes[self.current_cycle][voter] = target

    def get_vote_tally(self) -> Dict[Player, int]:
        """Get vote tallies for current cycle."""
        current_votes = self.get_current_cycle_votes()
        tally = {}
        for voter, target in current_votes.items():
            if target is not None:
                tally[target] = tally.get(target, 0) + 1
        return tally

    def get_majority_accused(self) -> Optional[Player]:
        """Check if any player has majority votes (>50% of total votes)."""
        current_votes = self.get_current_cycle_votes()
        if not current_votes:
            return None

        total_votes = sum(1 for target in current_votes.values() if target is not None)
        total_players = len(self.players)

        if total_votes == 0:
            return None

        tally = self.get_vote_tally()
        for player, vote_count in tally.items():
            if vote_count > (total_players / 2):
                return player
        return None


class StructuredSpyFallStateManager:
    """Manages Structured Edition SpyFall game state and transitions."""

    def __init__(self):
        """Initialize a new Structured SpyFall state manager."""
        self.game_state: Optional[StructuredSpyFallState] = None

    def initialize_game(self):
        """Initialize a new game state."""
        self.game_state = StructuredSpyFallState()

    def is_game_active(self) -> bool:
        """Check if the game is currently active."""
        return self.game_state is not None and self.game_state.round_active

    def add_player(self, player: Player):
        """Add a player to the game."""
        if self.game_state:
            if self.game_state.num_players() >= 8:
                raise GameStatePlayerFullError()
            elif player in self.game_state.players:
                raise GameStateError("Player already in game state.")
            else:
                self.game_state.add_player(player)
        else:
            raise GameStateError("Game state not initialized")

    def set_admin(self, player: Player):
        """Set a player as the game admin (owner)."""
        if self.game_state:
            self.game_state.set_admin(player)
        else:
            raise GameStateError("Game state not initialized")

    def remove_player(self, player: Player):
        """Remove a player from the game."""
        if self.game_state and player in self.game_state.players:
            self.game_state.remove_player(player)
        else:
            raise GameStateError("Player not found in game state.")

    def kick_player(self, admin: Player, target: Player):
        """Admin kicks a player from the game."""
        if not self.game_state:
            raise GameStateError("Game state not initialized")

        if not self.game_state.is_admin(admin):
            raise GameStateError("Only the admin can kick players")

        if target == admin:
            raise GameStateError("Admin cannot kick themselves")

        if target not in self.game_state.players:
            raise GameStateError("Target player not in game")

        self.remove_player(target)
        return {"success": True, "message": f"{target.name} was kicked by {admin.name}"}

    def leave_game(self, player: Player):
        """Player leaves the game voluntarily."""
        if not self.game_state:
            raise GameStateError("Game state not initialized")

        if player not in self.game_state.players:
            raise GameStateError("Player not in game")

        remaining_players = len(self.game_state.players) - 1

        self.remove_player(player)

        result = {"success": True, "message": f"{player.name} left the game"}
        if remaining_players > 0 and self.game_state.admin_player:
            result["new_admin"] = self.game_state.admin_player.name
        elif remaining_players == 0:
            result["game_ended"] = True

        return result

    def get_players(self):
        """Get the list of players in the game."""
        if self.game_state:
            return self.game_state.players
        else:
            raise GameStateError("Game state not initialized")

    def _pick_guess_and_guesses(self) -> Tuple[str, List[str]]:
        """Pick the target location and list of possible guesses."""
        from src.config.game_config import game_config

        if self.game_state is None:
            raise GameStateError("Game state not initialized")

        choices = game_config.get_entities_for_game()

        if self.game_state.pre_assigned_location:
            chosen_choice = self.game_state.pre_assigned_location
        else:
            chosen_choice = random.choice(choices)

        return chosen_choice, choices

    def _set_answerer_and_questioner_on_round_robin(self):
        if self.game_state is None:
            raise GameStateError("Game state not initialized")
        self.game_state.current_questioner = self.game_state.players[
            self.game_state.round_robin_turn
        ]
        self.game_state.expected_answerer = self.game_state.players[
            (self.game_state.round_robin_turn + 1) % len(self.game_state.players)
        ]

    def start_game(self) -> Dict[str, any]:
        """Start a new Structured Edition game."""
        if self.game_state and not self.game_state.round_active:
            if self.game_state.num_players() < 3:
                raise GameStateError("Not enough players to start the game.")

            if self.game_state.num_players() > 8:
                raise GameStatePlayerFullError()

            self.game_state.history_manager.clear_history()

            self.game_state.votes = {}

            if self.game_state.pre_assigned_spy:
                spy_player = self.game_state.pre_assigned_spy
            else:
                spy_player = random.choice(self.game_state.players)
            self.game_state.spy = spy_player

            target_guess, guesses = self._pick_guess_and_guesses()
            self.game_state.target_guess = target_guess
            self.game_state.guesses = guesses

            self.game_state.round_robin_turn = 0
            self.game_state.current_cycle = 0

            self.game_state.round_active = True
            self.game_state.num_rounds += 1

            self.game_state.phase = StructuredGamePhase.ROUND_ROBIN_QUESTION
            self._set_answerer_and_questioner_on_round_robin()

            self.game_state.history_manager.add_event(
                GameStartEvent(
                    round_number=self.game_state.num_rounds,
                    num_players=len(self.game_state.players),
                    first_questioner=self.game_state.current_questioner.name,  # type: ignore (it should be set but the linter bugged)
                )
            )

            return {
                "success": True,
                "permissions": self.get_permissions_info(),
            }

        else:
            raise GameStateError("Game is already active or not initialized.")

    def advance_round_robin(self):
        """Advance to next player in Round Robin phase."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")
        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        if self.game_state.phase not in [
            StructuredGamePhase.ROUND_ROBIN_ANSWER,
            StructuredGamePhase.ROUND_ROBIN_QUESTION,
        ]:
            raise GameStateError(
                f"Not in Round Robin phase. Current phase: {self.game_state.phase.value}"
            )

        self.game_state.round_robin_turn += 1

        if self.game_state.round_robin_turn >= self.game_state.num_players():
            self.game_state.current_cycle = 1
            self.game_state.phase = StructuredGamePhase.FREE_QUESTION

            self.game_state.current_questioner = self.game_state.players[0]
        else:
            logger.debug(f"Turn: {self.game_state.round_robin_turn}")
            self._set_answerer_and_questioner_on_round_robin()
            self.game_state.phase = StructuredGamePhase.ROUND_ROBIN_QUESTION

            logger.debug(f"PLAYER state {self.game_state.players}")
            logger.debug(
                f"Next questioner is {self.game_state.current_questioner.name}"
            )

    def ask_question(self, questioner: Player, target: Player, question: str):
        """Record a question asked by a player to another player.

        Permission: Only the current questioner can ask a question.
        """

        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        valid_phases = [
            StructuredGamePhase.ROUND_ROBIN_QUESTION,
            StructuredGamePhase.FREE_QUESTION,
        ]
        if self.game_state.phase not in valid_phases:
            raise GameStateError("Not in question phase.")
        if self.game_state.current_questioner is None:
            raise GameStateError(
                f"No current questioner set on the phase {self.game_state.phase.value}."
            )
        if questioner != self.game_state.current_questioner:
            raise GameStateError(
                f"Not your turn to ask a question. Waiting for {self.game_state.current_questioner.name} to ask."
            )
        if target not in self.game_state.players:
            raise GameStateError("Target player not in game.")

        if self.game_state.phase == StructuredGamePhase.ROUND_ROBIN_QUESTION:
            # In Round Robin, target must be the next player in sequence
            if target != self.game_state.expected_answerer:
                if self.game_state.expected_answerer is None:
                    raise GameStateError(
                        "The expected answerer in round robin is not set."
                    )
                target = self.game_state.expected_answerer

        else:
            self.game_state.expected_answerer = target

        self.game_state.history_manager.add_event(
            AskQuestionEvent(
                round_number=self.game_state.num_rounds,
                questioner=questioner.name,
                target=target.name,
                question=question,
            )
        )

        if self.game_state.phase == StructuredGamePhase.ROUND_ROBIN_QUESTION:
            self.game_state.phase = StructuredGamePhase.ROUND_ROBIN_ANSWER
        elif self.game_state.phase == StructuredGamePhase.FREE_QUESTION:
            self.game_state.phase = StructuredGamePhase.FREE_ANSWER

        return {
            "success": True,
            "permissions": self.get_permissions_info(),
        }

    def answer_question(self, answerer: Player, answer: str):
        """Record an answer from a player."""

        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        valid_phases = [
            StructuredGamePhase.ROUND_ROBIN_ANSWER,
            StructuredGamePhase.FREE_ANSWER,
        ]
        if self.game_state.phase not in valid_phases:
            raise GameStateError("Not in a phase where questions are being answered.")

        if (
            self.game_state.expected_answerer
            and answerer != self.game_state.expected_answerer
        ):
            raise GameStateError(
                f"It's not your turn to answer. Waiting for {self.game_state.expected_answerer.name} to answer."
            )

        self.game_state.history_manager.add_event(
            AnswerQuestionEvent(
                round_number=self.game_state.num_rounds,
                answerer=answerer.name,
                answer=answer,
            )
        )

        self.game_state.expected_answerer = None

        if self.game_state.phase == StructuredGamePhase.ROUND_ROBIN_ANSWER:
            self.advance_round_robin()
            logger.debug("continue round robin")
        elif self.game_state.phase == StructuredGamePhase.FREE_ANSWER:
            if self.game_state.current_cycle >= self.game_state.max_cycles:
                self.game_state.phase = StructuredGamePhase.FINAL_SPY_GUESS
            else:
                self.game_state.phase = StructuredGamePhase.SPY_GUESS_DECISION
                self.game_state.current_questioner = answerer

        return {
            "success": True,
            "phase": self.game_state.phase.value,
            "permissions": self.get_permissions_info(),
        }

    def spy_guess_location(self, spy: Player, guess: str) -> Dict[str, any]:
        """Process the spy's location guess."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")
        if self.game_state is None:
            raise GameStateError("Game is not set.")

        if self.game_state.phase not in [
            StructuredGamePhase.SPY_GUESS_DECISION,
            StructuredGamePhase.FINAL_SPY_GUESS,
        ]:
            raise GameStateError("Not in spy guess phase.")

        if spy != self.game_state.spy:
            raise GameStateError("Only the spy can guess the location.")
        if self.game_state.target_guess is None:
            raise GameStateError("Target guess location is not set.")

        is_correct = guess.lower() == self.game_state.target_guess.lower()

        self.game_state.history_manager.add_event(
            SpyGuessLocationEvent(
                round_number=self.game_state.num_rounds,
                spy=spy.name,
                guess=guess,
                correct=is_correct,
                target=self.game_state.target_guess,
            )
        )

        winner = "spy" if is_correct else "non_spies"
        if is_correct:
            self.game_state._spy_guessed_correctly = True

        round_scores = self.game_state.calculate_round_scores(winner, spy)
        self.game_state.apply_scores(round_scores)

        self.end_round()

        if is_correct:
            return {
                "spy_wins": True,
                "message": f"Spy {spy.name} correctly guessed the location: {guess}!",
                "winner": "spy",
                "spy": spy.name,
                "spy_id": spy.player_id,
                "correct_location": self.game_state.target_guess,
                "round_scores": {p.name: s for p, s in round_scores.items()},
                "total_scores": {
                    p.name: p.total_score for p in self.game_state.players
                },
            }
        else:
            return {
                "spy_wins": False,
                "message": f"Spy {spy.name} guessed wrong! Location was {self.game_state.target_guess}, not {guess}.",
                "winner": "non_spies",
                "spy": spy.name,
                "spy_id": spy.player_id,
                "correct_location": self.game_state.target_guess,
                "round_scores": {p.name: s for p, s in round_scores.items()},
                "total_scores": {
                    p.name: p.total_score for p in self.game_state.players
                },
            }

    def skip_spy_guess(self, spy: Player):
        """Spy skips their guess opportunity."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state is None:
            raise GameStateError("Game is not set.")

        if self.game_state.phase not in [
            StructuredGamePhase.SPY_GUESS_DECISION,
            StructuredGamePhase.FINAL_SPY_GUESS,
        ]:
            raise GameStateError("Not in spy guess decision phase.")

        if spy != self.game_state.spy:
            raise GameStateError("Only the spy can skip their guess.")

        if self.game_state.phase == StructuredGamePhase.SPY_GUESS_DECISION:
            self.game_state.phase = StructuredGamePhase.ACCUSATION_VOTE
        else:
            self.game_state.phase = StructuredGamePhase.FINAL_VOTE

        self.game_state.history_manager.add_event(
            SkipTurnEvent(round_number=self.game_state.num_rounds)
        )

        return {
            "success": True,
            "phase": "accusation_vote",
            "permissions": self.get_permissions_info(),
        }

    def cast_vote(self, voter: Player, target: Optional[Player]):
        """Cast a vote for a player (or None to skip)."""
        if self.game_state is None:
            raise GameStateError("Game state is not set.")
        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state.phase not in [
            StructuredGamePhase.ACCUSATION_VOTE,
            StructuredGamePhase.FINAL_VOTE,
        ]:
            raise GameStateError("Not in voting phase.")

        if voter not in self.game_state.players:
            raise GameStateError("Voter not in game.")

        if target is not None and target not in self.game_state.players:
            raise GameStateError("Vote target not in game.")

        current_votes = self.game_state.get_current_cycle_votes()
        if voter in current_votes:
            raise GameStateError("Player has already voted in this round.")

        self.game_state.cast_vote(voter, target)

        target_name = target.name if target else "SKIP"
        self.game_state.history_manager.add_event(
            VoteEvent(
                round_number=self.game_state.num_rounds,
                voter=voter.name,
                suspect=target_name,
            )
        )

        return {
            "success": True,
            "voted_for": target_name,
            "permissions": self.get_permissions_info(),
        }

    def tally_votes(self) -> Dict[str, any]:
        """Count votes and determine if majority accused someone."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        if self.game_state.spy is None:
            raise GameStateError("Spy not assigned in game state.")

        if self.game_state.phase not in [
            StructuredGamePhase.ACCUSATION_VOTE,
            StructuredGamePhase.FINAL_VOTE,
        ]:
            raise GameStateError("Not in voting phase.")

        accused = self.game_state.get_majority_accused()
        vote_breakdown = self.game_state.get_vote_tally()

        if not accused:
            is_final = self.game_state.phase == StructuredGamePhase.FINAL_VOTE

            if is_final:
                round_scores = self.game_state.calculate_round_scores(
                    "spy", self.game_state.spy
                )
                self.game_state.apply_scores(round_scores)
                current_vote = self.game_state.get_current_cycle_votes()
                if current_vote is None:
                    raise GameStateError("No votes found for final tally.")
                self.game_state.history_manager.add_event(
                    VoteFinalNoMajorityEvent(
                        round_number=self.game_state.num_rounds,
                        vote_counts={
                            (target.name if target else "SKIP"): count
                            for target, count in self.game_state.get_vote_tally().items()
                        },
                    )
                )
                self.end_round()
                return {
                    "majority_voted": False,
                    "message": "Final vote failed - no majority. Spy survives and wins!",
                    "winner": "spy",
                    "vote_breakdown": vote_breakdown,
                    "spy": self.game_state.spy.name,
                    "spy_id": self.game_state.spy.player_id,
                    "location": self.game_state.target_guess,
                    "round_scores": {p.name: s for p, s in round_scores.items()},
                    "total_scores": {
                        p.name: p.total_score for p in self.game_state.players
                    },
                }
            else:
                self.advance_to_next_cycle()
                return {
                    "majority_voted": False,
                    "message": "No majority vote. Game continues to next cycle.",
                    "vote_breakdown": vote_breakdown,
                    "next_cycle": self.game_state.current_cycle,
                    "permissions": self.get_permissions_info(),
                }

        is_spy = self.game_state.is_spy(accused)

        vote_tally = self.game_state.get_vote_tally()
        votes_for_accused = vote_tally.get(accused, 0)

        self.game_state.history_manager.add_event(
            VoteMajorityEvent(
                round_number=self.game_state.num_rounds,
                accused=accused.name,
                votes=votes_for_accused,
                was_spy=is_spy,
            )
        )

        winner = "non_spies" if is_spy else "spy"
        round_scores = self.game_state.calculate_round_scores(
            winner, self.game_state.spy
        )
        self.game_state.apply_scores(round_scores)

        self.end_round()

        if is_spy:
            return {
                "majority_voted": True,
                "accused": accused.name,
                "accused_id": accused.player_id,
                "vote_breakdown": vote_breakdown,
                "was_spy": True,
                "winner": "non_spies",
                "message": f"Vote passed! {accused.name} is the SPY! Non-spies WIN!",
                "spy": accused.name,
                "spy_id": accused.player_id,
                "location": self.game_state.target_guess,
                "round_scores": {p.name: s for p, s in round_scores.items()},
                "total_scores": {
                    p.name: p.total_score for p in self.game_state.players
                },
            }
        else:
            return {
                "majority_voted": True,
                "accused": accused.name,
                "accused_id": accused.player_id,
                "was_spy": False,
                "vote_breakdown": vote_breakdown,
                "winner": "spy",
                "message": f"Vote passed! {accused.name} is NOT the spy! SPY WINS!",
                "spy": self.game_state.spy.name,
                "spy_id": self.game_state.spy.player_id,
                "location": self.game_state.target_guess,
                "round_scores": {p.name: s for p, s in round_scores.items()},
                "total_scores": {
                    p.name: p.total_score for p in self.game_state.players
                },
            }

    def advance_to_next_cycle(self):
        """Advance to the next cycle or final phase."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        self.game_state.current_cycle += 1

        self.game_state.phase = StructuredGamePhase.FREE_QUESTION

    def start_final_phase(self):
        """Start the final phase (final guess + final vote)."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")
        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        self.game_state.phase = StructuredGamePhase.FINAL_SPY_GUESS

    def skip_final_spy_guess(self, spy: Player):
        """Spy skips final guess opportunity."""

        if self.game_state is None:
            raise GameStateError("Game state is not initialized.")

        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state.phase != StructuredGamePhase.FINAL_SPY_GUESS:
            raise GameStateError("Not in final spy guess phase.")

        if spy != self.game_state.spy:
            raise GameStateError("Only the spy can skip their final guess.")

        self.game_state.phase = StructuredGamePhase.FINAL_VOTE

        self.game_state.history_manager.add_event(
            SkipTurnEvent(round_number=self.game_state.num_rounds)
        )

        return {
            "success": True,
            "phase": "final_vote",
            "permissions": self.get_permissions_info(),
        }

    def end_round(self):
        """End the current game round."""
        if self.game_state:
            self.game_state.round_active = False
            self.game_state.phase = StructuredGamePhase.END_GAME

    def save_game_history_to_file(self, game_id: str) -> Optional[str]:
        """Save the current game history to a file and return the filepath.

        Args:
            game_id: The game identifier to use in the filename

        Returns:
            Optional[str]: The filepath where history was saved, or None if no history exists.
        """
        import os

        if os.environ.get(
            "DISABLE_GAME_HISTORY_FILES", "false"
        ).lower() == "true" or game_id.startswith("test_"):
            return None

        if not self.game_state or not self.game_state.history_manager.get_event_count():
            return None

        from datetime import datetime

        import yaml

        history_dir = os.path.join(os.getcwd(), "game_history")
        os.makedirs(history_dir, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"game_{game_id}_{timestamp}.yaml"
        filepath = os.path.join(history_dir, filename)

        history_data = {
            "game_id": game_id,
            "round_number": self.game_state.num_rounds,
            "timestamp": timestamp,
            "players": [
                {
                    "name": p.name,
                    "player_id": p.player_id,
                    "total_score": p.total_score,
                    "was_spy": p == self.game_state.spy,
                }
                for p in self.game_state.players
            ],
            "winner": None,
            "location": self.game_state.target_guess,
            "spy": self.game_state.spy.name if self.game_state.spy else None,
            "round_scores": {
                p.name: self.game_state.round_scores.get(p, 0)
                for p in self.game_state.players
            },
            "events": self.game_state.history_manager.to_dict_list(),
        }

        if self.game_state.round_scores and self.game_state.spy:
            spy_score = self.game_state.round_scores.get(self.game_state.spy, 0)
            if spy_score > 0:
                history_data["winner"] = "spy"
            else:
                history_data["winner"] = "non_spies"

        with open(filepath, "w") as f:
            yaml.dump(history_data, f, default_flow_style=False, sort_keys=False)

        return filepath

    def get_round_recap(self, game_id: str) -> Dict[str, Any]:
        """Generate a comprehensive recap of the just-ended round.

        Args:
            game_id: The game identifier

        Returns:
            Dict containing round summary, scores, key events, and statistics.
        """
        if not self.game_state:
            return {}

        history = self.game_state.history_manager

        question_events = history.get_events_by_type(AskQuestionEvent)
        answer_events = history.get_events_by_type(AnswerQuestionEvent)
        vote_events = history.get_events_by_type(VoteMajorityEvent)
        spy_guess_events = history.get_events_by_type(SpyGuessLocationEvent)
        surrender_events = history.get_events_by_type(SurrenderEvent)

        recap = {
            "game_id": game_id,
            "round_number": self.game_state.num_rounds,
            "winner": None,
            "location": self.game_state.target_guess,
            "spy": {
                "name": self.game_state.spy.name if self.game_state.spy else None,
                "player_id": (
                    self.game_state.spy.player_id if self.game_state.spy else None
                ),
            },
            "players": [
                {"name": p.name, "player_id": p.player_id}
                for p in self.game_state.players
            ],
            "round_scores": {
                p.name: self.game_state.round_scores.get(p, 0)
                for p in self.game_state.players
            },
            "total_scores": {p.name: p.total_score for p in self.game_state.players},
            "statistics": {
                "total_questions": len(question_events),
                "total_answers": len(answer_events),
                "cycles_completed": self.game_state.current_cycle,
                "votes_held": len(vote_events),
                "spy_guessed": len(spy_guess_events) > 0,
            },
            "key_events": [],
        }

        if self.game_state.round_scores and self.game_state.spy:
            spy_score = self.game_state.round_scores.get(self.game_state.spy, 0)
            if spy_score > 0:
                recap["winner"] = "spy"
                recap["win_reason"] = "Spy won this round"
            else:
                recap["winner"] = "non_spies"
                recap["win_reason"] = "Non-spies won this round"

        if surrender_events:
            surrender_event = surrender_events[0]
            recap["key_events"].append(
                {
                    "type": "surrender",
                    "surrendering_player": surrender_event.surrendering_player,
                    "is_spy_surrendering": surrender_event.is_spy_surrendering,
                    "winner": surrender_event.winner,
                }
            )

        if spy_guess_events:
            guess_event = spy_guess_events[0]
            recap["key_events"].append(
                {
                    "type": "spy_guess",
                    "spy": guess_event.spy,
                    "guess": guess_event.guess,
                    "was_correct": guess_event.guess == self.game_state.target_guess,
                }
            )

        if vote_events:
            vote_event = vote_events[0]
            recap["key_events"].append(
                {
                    "type": "vote_majority",
                    "accused": vote_event.accused,
                    "votes": vote_event.votes,
                    "was_spy": vote_event.was_spy,
                }
            )

        if question_events:
            first_q = question_events[0]
            recap["key_events"].append(
                {
                    "type": "first_question",
                    "questioner": first_q.questioner,
                    "target": first_q.target,
                    "question": first_q.question,
                }
            )

            if len(question_events) > 1:
                last_q = question_events[-1]
                recap["key_events"].append(
                    {
                        "type": "last_question",
                        "questioner": last_q.questioner,
                        "target": last_q.target,
                        "question": last_q.question,
                    }
                )

        return recap

    def get_current_phase(self) -> StructuredGamePhase:
        """Get the current game phase."""
        if self.game_state:
            return self.game_state.phase
        return StructuredGamePhase.NOT_STARTED

    def get_game_state(self):
        """Get the current game state."""
        return self.game_state

    def get_game_history(self) -> List[Dict]:
        """Get the game history log as a list of dictionaries."""
        if self.game_state:
            return self.game_state.history_manager.to_dict_list()
        return []

    def get_available_guesses(self) -> List[str]:
        """Get the list of possible location guesses."""
        if self.game_state:
            return self.game_state.guesses
        return []

    def get_target_guess_for_non_spy(self, player: Player) -> Optional[str]:
        """Get the actual location for non-spy players."""
        if self.game_state and not self.game_state.is_spy(player):
            return self.game_state.target_guess
        return None

    def check_time_up(self) -> Dict[str, any]:
        """Handle when time runs out - spy wins by default."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        self.game_state.history_manager.add_event(
            TimeUpEvent(round_number=self.game_state.num_rounds)
        )

        round_scores = self.game_state.calculate_round_scores(
            "spy", self.game_state.spy
        )
        self.game_state.apply_scores(round_scores)

        self.end_round()

        return {
            "time_up": True,
            "winner": "spy",
            "message": f"Time's up! The spy {self.game_state.spy.name} survives and WINS!",
            "spy": self.game_state.spy.name,
            "spy_id": self.game_state.spy.player_id,
            "location": self.game_state.target_guess,
            "round_scores": {p.name: s for p, s in round_scores.items()},
            "total_scores": {p.name: p.total_score for p in self.game_state.players},
        }

    def get_cycle_info(self) -> Dict[str, any]:
        """Get information about current cycle and phase."""
        if not self.game_state:
            return {"cycle": 0, "phase": "not_started", "max_cycles": 5}

        return {
            "cycle": self.game_state.current_cycle,
            "phase": self.game_state.phase.value,
            "max_cycles": self.game_state.max_cycles,
            "round_robin_turn": self.game_state.round_robin_turn,
            "current_questioner": (
                self.game_state.current_questioner.name
                if self.game_state.current_questioner
                else None
            ),
        }

    def get_vote_summary(self, cycle: Optional[int] = None) -> Dict[str, any]:
        """Get vote summary for a specific cycle or current cycle."""
        if not self.game_state:
            return {"votes": {}, "tally": {}}

        target_cycle = cycle if cycle is not None else self.game_state.current_cycle
        votes = self.game_state.votes.get(target_cycle, {})

        vote_dict = {}
        tally = {}

        for voter, target in votes.items():
            target_name = target.name if target else "SKIP"
            vote_dict[voter.name] = target_name

            if target:
                tally[target.name] = tally.get(target.name, 0) + 1

        return {"cycle": target_cycle, "votes": vote_dict, "tally": tally}

    def get_scores(self) -> Dict[str, any]:
        """Get current round and total scores for all players."""
        if not self.game_state:
            return {"round_scores": {}, "total_scores": {}}

        return {
            "round_scores": {
                p.name: self.game_state.round_scores.get(p, 0)
                for p in self.game_state.players
            },
            "total_scores": {p.name: p.total_score for p in self.game_state.players},
            "admin": (
                self.game_state.admin_player.name
                if self.game_state.admin_player
                else None
            ),
        }

    def get_permissions_info(self) -> Dict[str, any]:
        """Get current permissions for embedding in events.

        Returns permission information to be included in game events.
        """
        if not self.game_state:
            return {
                "phase": "not_started",
                "allowed_actions": {},
                "waiting_for": "Game not started",
            }

        phase = self.game_state.phase
        permissions = {
            "phase": phase.value,
            "cycle": self.game_state.current_cycle,
            "allowed_actions": {},
            "waiting_for": "",
        }

        if phase == StructuredGamePhase.NOT_STARTED:
            permissions["waiting_for"] = "Game not started yet"
            permissions["allowed_actions"]["start_game"] = (
                [self.game_state.admin_player.player_id]
                if self.game_state.admin_player
                else []
            )

        elif phase == StructuredGamePhase.ROUND_ROBIN_QUESTION:
            if self.game_state.current_questioner:
                permissions["allowed_actions"]["ask_question"] = [
                    self.game_state.current_questioner.player_id
                ]

                if not self.game_state.expected_answerer:
                    raise GameStateError(
                        "No expected answerer set for Round Robin phase"
                    )
                permissions["allowed_actions"]["answer_question"] = (
                    self.game_state.expected_answerer.player_id
                )
                permissions["waiting_for"] = (
                    f"Waiting for {self.game_state.current_questioner.name} to ask a question to {self.game_state.expected_answerer.name}"
                )

        elif phase == StructuredGamePhase.FREE_QUESTION:
            if self.game_state.current_questioner:
                permissions["allowed_actions"]["ask_question"] = [
                    self.game_state.current_questioner.player_id
                ]
                permissions["waiting_for"] = (
                    f"Waiting for {self.game_state.current_questioner.name} to ask a question"
                )
        elif (
            phase == StructuredGamePhase.FREE_ANSWER
            or phase == StructuredGamePhase.ROUND_ROBIN_ANSWER
        ):
            if self.game_state.expected_answerer:
                permissions["allowed_actions"]["answer_question"] = [
                    self.game_state.expected_answerer.player_id
                ]
                permissions["waiting_for"] = (
                    f"Waiting for {self.game_state.expected_answerer.name} to answer"
                )

        elif phase in [
            StructuredGamePhase.SPY_GUESS_DECISION,
            StructuredGamePhase.FINAL_SPY_GUESS,
        ]:
            if self.game_state.spy:
                permissions["allowed_actions"]["spy_guess"] = [
                    self.game_state.spy.player_id
                ]
                permissions["allowed_actions"]["spy_skip_guess"] = [
                    self.game_state.spy.player_id
                ]
                phase_name = (
                    "final spy guess"
                    if phase == StructuredGamePhase.FINAL_SPY_GUESS
                    else "spy guess"
                )
                permissions["waiting_for"] = (
                    f"Waiting for the spy to guess or skip ({phase_name})"
                )

        elif phase in [
            StructuredGamePhase.ACCUSATION_VOTE,
            StructuredGamePhase.FINAL_VOTE,
        ]:
            all_player_ids = [p.player_id for p in self.game_state.players]
            permissions["allowed_actions"]["cast_vote"] = all_player_ids

            current_votes = self.game_state.get_current_cycle_votes()
            voted_player_ids = [p.player_id for p in current_votes.keys()]
            not_voted = [pid for pid in all_player_ids if pid not in voted_player_ids]

            phase_name = (
                "final vote" if phase == StructuredGamePhase.FINAL_VOTE else "vote"
            )
            if not_voted:
                permissions["waiting_for"] = (
                    f"Waiting for {len(not_voted)} player(s) to vote ({phase_name})"
                )
                permissions["players_not_voted"] = not_voted
            else:
                permissions["waiting_for"] = (
                    f"All votes cast, ready to tally ({phase_name})"
                )
                permissions["allowed_actions"]["tally_votes"] = (
                    [self.game_state.admin_player.player_id]
                    if self.game_state.admin_player
                    else []
                )

        elif phase == StructuredGamePhase.END_GAME:
            permissions["waiting_for"] = "Game ended"

        return permissions

    def skip_to_next_turn(self):
        """Handle timeout by skipping to next player's turn.

        This method handles different timeout scenarios based on current phase:
        - Round Robin: Advance to next player, staying in Round Robin
        - Free Question: Skip to next cycle
        - Other phases: Not applicable for structured game
        """
        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        if self.game_state.phase == StructuredGamePhase.ROUND_ROBIN_QUESTION:
            self.advance_round_robin()
        elif self.game_state.phase == StructuredGamePhase.FREE_QUESTION:
            self.advance_to_next_cycle()
        else:
            pass

    def handle_spy_guess_timeout(self):
        """
        Handle timeout when spy doesn't respond in SPY_GUESS_DECISION or FINAL_SPY_GUESS phase.
        """
        if self.game_state is None:
            raise GameStateError("Game state is not set")

        # Check if we're in a valid spy guess phase (must use 'and' not 'or')
        if self.game_state.phase not in [
            StructuredGamePhase.SPY_GUESS_DECISION,
            StructuredGamePhase.FINAL_SPY_GUESS,
        ]:
            raise GameStateError(
                f"Not in spy guess phase. Current phase: {self.game_state.phase.value}"
            )

        if self.game_state.phase == StructuredGamePhase.SPY_GUESS_DECISION:
            self.game_state.phase = StructuredGamePhase.ACCUSATION_VOTE
        elif self.game_state.phase == StructuredGamePhase.FINAL_SPY_GUESS:
            self.game_state.phase = StructuredGamePhase.FINAL_VOTE

    def handle_answer_timeout(self):
        """Handle timeout when player doesn't answer a question.

        According to rulebook:
        - If not in Round Robin: Go to guessing phase
        - If in Round Robin: Proceed as usual (advance turn)
        """
        if not self.is_game_active():
            raise GameStateError("Game is not active.")
        if self.game_state is None:
            raise GameStateError("Game state is not set.")
        if self.game_state.phase == StructuredGamePhase.ROUND_ROBIN_ANSWER:
            self.advance_round_robin()
        elif self.game_state.phase == StructuredGamePhase.FREE_ANSWER:
            self.game_state.phase = StructuredGamePhase.SPY_GUESS_DECISION
        else:
            pass

    def surrender_game(self, surrendering_player: Player) -> Dict[str, any]:
        """Handle player surrender, ending the game with opposite team winning."""
        if not self.is_game_active():
            raise GameStateError("Game is not active.")

        if self.game_state is None:
            raise GameStateError("Game state is not set.")

        if self.game_state.spy is None:
            raise GameStateError("No spy assigned in game.")

        if surrendering_player not in self.game_state.players:
            raise GameStateError("Surrendering player not in game.")

        is_spy_surrendering = self.game_state.is_spy(surrendering_player)

        if is_spy_surrendering:
            winner = "non_spies"
            round_scores = self.game_state.calculate_round_scores(
                "non_spies", self.game_state.spy
            )
        else:
            winner = "spy"
            round_scores = self.game_state.calculate_round_scores(
                "spy", self.game_state.spy
            )

        self.game_state.history_manager.add_event(
            SurrenderEvent(
                round_number=self.game_state.num_rounds,
                surrendering_player=surrendering_player.name,
                is_spy_surrendering=is_spy_surrendering,
                winner=winner,
            )
        )

        self.game_state.apply_scores(round_scores)
        self.end_round()

        if is_spy_surrendering:
            message = f"Spy {surrendering_player.name} surrendered! Non-spies WIN!"
        else:
            message = f"{surrendering_player.name} surrendered! Spy {self.game_state.spy.name} WINS!"

        return {
            "success": True,
            "winner": winner,
            "surrendering_player": surrendering_player.name,
            "surrendering_player_id": surrendering_player.player_id,
            "is_spy_surrendering": is_spy_surrendering,
            "spy": self.game_state.spy.name,
            "spy_id": self.game_state.spy.player_id,
            "correct_location": self.game_state.target_guess,
            "message": message,
            "round_scores": {p.name: s for p, s in round_scores.items()},
            "total_scores": {p.name: p.total_score for p in self.game_state.players},
        }
