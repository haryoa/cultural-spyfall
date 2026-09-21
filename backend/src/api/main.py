"""REST and WebSocket endpoints for structured Spyfall games."""

import os
import secrets
from asyncio.log import logger
from typing import List

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from src.api.event_manager import EventMessageBroadcastManager
from src.api.game_manager import game_manager
from src.api.main_utils import check_vote_is_done
from src.api.models import (
    AnswerRequest,
    AssignLocationRequest,
    AssignSpyRequest,
    GameCreateRequest,
    GameResponse,
    GameStateResponse,
    KickPlayerRequest,
    LeaveGameRequest,
    PlayerCreateRequest,
    PlayerResponse,
    QuestionRequest,
    SkipSpyGuessRequest,
    SpyGuessRequest,
    StructuredVoteRequest,
    SurrenderRequest,
)
from src.api.timer_manager import timer_manager
from src.api.websocket_manager import websocket_manager
from src.config.game_config import game_config
from src.exception import GameStateError, GameStatePlayerFullError
from src.game.structured_state_manager import (
    StructuredGamePhase,
    StructuredSpyFallStateManager,
)

app = FastAPI(
    title="SpyFall Game API",
    description="Backend API for SpyFall game with Discord/Slack bot integration",
    version="1.0.0",
)

cors_settings = game_config.get_cors_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_settings["allow_origins"],
    allow_credentials=cors_settings["allow_credentials"],
    allow_methods=cors_settings["allow_methods"],
    allow_headers=cors_settings["allow_headers"],
)

ADMIN_KEY = os.getenv("SPYFALL_ADMIN_KEY") or secrets.token_urlsafe(32)

DISABLE_GAME_HISTORY_FILES = (
    os.getenv("DISABLE_GAME_HISTORY_FILES", "false").lower() == "true"
)

if game_config.should_generate_admin_key_file():
    admin_key_file = game_config.get_admin_key_file_path()
    with open(admin_key_file, "w") as f:
        f.write(f"Admin Key: {ADMIN_KEY}\n")
        f.write("=" * 80 + "\n")
        f.write("Use this key for admin endpoints like /games/{game_id}/assign-spy\n")
        if DISABLE_GAME_HISTORY_FILES:
            f.write("Game history file saving: DISABLED (test mode)\n")
        else:
            f.write(
                f"Game history directory: {game_config.get_game_history_directory()}\n"
            )
        f.write("=" * 80 + "\n")

event_broadcast_manager = EventMessageBroadcastManager(websocket_manager)


@app.on_event("startup")
async def startup_event():
    logger.info("Loaded %d entities", len(game_config.get_all_entities()))


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "message": "SpyFall API is running",
        "admin_key_hint": "Set SPYFALL_ADMIN_KEY in backend/.env for controlled experiments",
    }


@app.get("/games", response_model=List[str])
async def list_games():
    """List all active games."""
    return game_manager.list_games()


@app.post("/games", response_model=GameResponse)
async def create_game(request: GameCreateRequest):
    """Create a new game."""
    try:
        game_id = game_manager.create_game(
            creator_player_id=request.creator_player_id,
            game_id=request.game_id,
            game_mode=request.game_mode,
            creator_name=request.creator_name,
        )

        game_info = game_manager.get_game_info(game_id)

        await websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": "game_created",
                "game_id": game_id,
                "creator": request.creator_player_id,
            },
        )

        return GameResponse(**game_info)

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/games/{game_id}", response_model=GameResponse)
async def get_game(game_id: str):
    """Get game information."""
    try:
        game_info = game_manager.get_game_info(game_id)
        return GameResponse(**game_info)
    except GameStateError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/games/{game_id}/state", response_model=GameStateResponse)
async def get_game_state(game_id: str):
    """Get full game state (for debugging/admin)."""
    try:
        game = game_manager.get_game(game_id)
        state = game.get_game_state()

        players = [
            PlayerResponse(
                player_id=p.player_id, name=p.name, user_type=p.user_type.value
            )
            for p in game.get_players()
        ]

        votes = {}
        if state and state.votes:
            if hasattr(state, "current_cycle"):
                current_cycle_votes = state.votes.get(state.current_cycle, {})
                votes = {
                    voter.player_id: [target.player_id if target else "SKIP"]
                    for voter, target in current_cycle_votes.items()
                }

        cycle = None
        if isinstance(game, StructuredSpyFallStateManager) and state:
            if hasattr(state, "current_cycle"):
                cycle = state.current_cycle

        return GameStateResponse(
            game_id=game_id,
            phase=state.phase.value if state else "not_started",
            round_active=state.round_active if state else False,
            num_rounds=state.num_rounds if state else 0,
            players=players,
            current_questioner=(
                state.current_questioner.player_id
                if state and state.current_questioner
                else None
            ),
            spy_id=(state.spy.player_id if state and state.spy else None),
            location=(state.target_guess if state and state.target_guess else None),
            votes=votes,
            available_guesses=game.get_available_guesses(),
            cycle=cycle,
        )

    except GameStateError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/games/{game_id}/players")
async def add_player(game_id: str, request: PlayerCreateRequest):
    """Add a player to a game."""
    try:
        player = game_manager.add_player_to_game(
            game_id, request.player_id, request.name, request.user_type
        )

        await websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": "player_joined",
                "game_id": game_id,
                "player": {
                    "player_id": player.player_id,
                    "name": player.name,
                    "user_type": player.user_type.value,
                },
            },
        )

        return PlayerResponse(
            player_id=player.player_id,
            name=player.name,
            user_type=player.user_type.value,
        )

    except (GameStateError, GameStatePlayerFullError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/games/{game_id}/players/{player_id}")
async def remove_player(game_id: str, player_id: str):
    """Remove a player from a game."""
    try:
        game_manager.remove_player_from_game(player_id)

        await websocket_manager.broadcast_to_game(
            game_id, {"type": "player_left", "game_id": game_id, "player_id": player_id}
        )

        return {"message": f"Player {player_id} removed from game {game_id}"}

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/start")
async def start_game(game_id: str):
    """Start a game."""
    try:
        game = game_manager.get_game(game_id)
        result = game.start_game()

        state = game.get_game_state()

        if state is None:
            raise GameStateError(
                "Failed to retrieve game state after starting the game"
            )
        current_phase = state.phase

        await timer_manager.start_phase_timer(game_id, current_phase, None)

        if state is None:
            raise GameStateError(
                "Failed to retrieve game state after starting the game"
            )

        if state.current_questioner is None:
            raise GameStateError("No questioner assigned after starting the game")

        permissions = result.get("permissions", None)
        if permissions is None:
            raise GameStateError(
                "Failed to retrieve permissions after starting the game"
            )

        await event_broadcast_manager.game_started(
            game_id=game_id,
            num_rounds=state.num_rounds,
            first_questioner_id=state.current_questioner.player_id,
            first_questioner_name=state.current_questioner.name,
            phase=state.phase.value,
            permissions=permissions,
        )

        return {"message": f"Game {game_id} started", "round": state.num_rounds}

    except (GameStateError, GameStatePlayerFullError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/answers")
async def answer_question(game_id: str, request: AnswerRequest):
    """Answer a question in the game."""
    try:
        game = game_manager.get_game(game_id)
        answerer = game_manager.get_player_in_game(game_id, request.answerer_id)

        if not answerer:
            raise HTTPException(status_code=404, detail="Player not found in game")

        result = game.answer_question(answerer, request.answer)

        game_state = game.get_game_state()
        if game_state is None:
            raise GameStateError(
                f"Failed to retrieve game state {game_id} after answering question"
            )
        current_phase = game_state.phase
        logger.debug(f"Answer: {request.answer}")

        if current_phase is None and game_state.phase is None:
            raise GameStateError(
                f"Failed to retrieve current phase for game {game_id} after answering question"
            )

        permissions = result.get("permissions", None)
        if permissions is None:
            raise GameStateError(
                "Failed to retrieve permissions after starting the game"
            )

        await event_broadcast_manager.question_answered(
            game_id=game_id,
            answerer_name=answerer.name,
            answerer_id=answerer.player_id,
            answer_text=request.answer,
            phase=current_phase.value,
            permissions=permissions,
        )

        await timer_manager.start_phase_timer(game_id, current_phase, None)

        return {"message": "Answer recorded successfully"}

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/spy-guess")
async def spy_guess_location(game_id: str, request: SpyGuessRequest):
    """Spy attempts to guess the location."""
    try:
        game = game_manager.get_game(game_id)

        spy_player = game_manager.get_player_in_game(game_id, request.spy_id)
        if spy_player is None:
            raise HTTPException(status_code=404, detail="Player not found in game")

        result = game.spy_guess_location(spy_player, request.guess)

        await timer_manager.cancel_timer(game_id)

        await event_broadcast_manager.spy_made_guess(
            game_id=game_id,
            result=result,
            guess=request.guess,
            correct_location=result.get("correct_location"),
        )

        if isinstance(game, StructuredSpyFallStateManager):
            try:
                filepath = game.save_game_history_to_file(game_id)
                logger.info(f"Game {game_id} history saved to {filepath}")
            except Exception as e:
                logger.error(f"Failed to save game history for {game_id}: {e}")

            try:
                recap = game.get_round_recap(game_id)
            except Exception as e:
                logger.error(f"Failed to generate recap for {game_id}: {e}")
                recap = None
        else:
            recap = None

        await event_broadcast_manager.game_ended(
            game_id=game_id,
            winning_team=result.get("winner"),
            spy_name=result.get("spy"),
            spy_id=result.get("spy_id"),
            location=result.get("correct_location"),
            reason="spy_guessed",
            message=result.get("message"),
            phase=game.get_current_phase().value,
            recap=recap,
        )

        return result

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/skip-spy-guess")
async def skip_spy_guess(game_id: str, request: SkipSpyGuessRequest):
    """Skip the spy guess phase.

    For classic mode: transitions to call votes phase.
    For structured mode: transitions to accusation vote phase.
    """
    try:
        game = game_manager.get_game(game_id)
        player = game_manager.get_player_in_game(game_id, request.player_id)

        if not player:
            raise HTTPException(status_code=404, detail="Player not found in game")

        result = game.skip_spy_guess(player)

        await timer_manager.cancel_timer(game_id)

        permissions = result.get("permissions")

        if permissions is None:
            raise GameStateError(
                "Failed to retrieve permissions after skipping spy guess phase"
            )

        await event_broadcast_manager.spy_skip_guess(
            game_id=game_id,
            phase=result["phase"],
            cycle=game.get_cycle_info()["cycle"],
            permissions=permissions,
        )

        game_state = game.get_game_state()
        if game_state is None:
            raise GameStateError(
                f"Failed to retrieve game state {game_id} after skipping spy guess"
            )
        current_phase = game_state.phase
        if current_phase is None:
            raise GameStateError(
                f"Failed to retrieve current phase for game {game_id} after skipping spy guess"
            )

        await timer_manager.start_phase_timer(game_id, current_phase, None)
        return result

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/assign-spy")
async def assign_spy(game_id: str, request: AssignSpyRequest):
    """Admin endpoint: Manually assign a player as the spy for all future rounds.

    Requires admin key authorization for controlled experiments.
    The assigned spy persists across game rounds until changed or cleared.

    Set new_spy_id to null to clear the pre-assignment and return to random selection.
    """
    try:
        if request.admin_key != ADMIN_KEY:
            raise HTTPException(status_code=403, detail="Invalid admin key")

        game = game_manager.get_game(game_id)

        game_state = game.get_game_state()

        if game_state is None:
            raise GameStateError(
                f"Failed to retrieve game state {game_id} for assign spy operation"
            )

        valid_phases = [StructuredGamePhase.NOT_STARTED, StructuredGamePhase.END_GAME]
        if game_state.phase not in valid_phases:
            raise HTTPException(
                status_code=400,
                detail="Cannot assign spy after game has started. Spy would already know the location! Wait until game ends.",
            )

        old_spy = game_state.pre_assigned_spy

        if request.new_spy_id is None:
            game_state.pre_assigned_spy = None
            logger.debug(f"[ADMIN] Pre-assigned spy cleared in game {game_id}")

            return {
                "success": True,
                "message": "Pre-assigned spy cleared. Future games will use random spy selection.",
                "old_spy_id": old_spy.player_id if old_spy else None,
                "old_spy_name": old_spy.name if old_spy else None,
                "new_spy_id": None,
                "new_spy_name": None,
            }

        new_spy = game_manager.get_player_in_game(game_id, request.new_spy_id)
        if not new_spy:
            raise HTTPException(
                status_code=404, detail=f"Player {request.new_spy_id} not found in game"
            )

        # Set the pre-assigned spy (persists across rounds)
        if isinstance(game, StructuredSpyFallStateManager):
            game_state.pre_assigned_spy = new_spy
        else:
            game_state.spy = new_spy

        logger.debug(
            f"[ADMIN] Pre-assigned spy in game {game_id}: {new_spy.name} (persists across rounds)"
        )

        return {
            "success": True,
            "message": f"Spy will be {new_spy.name} for all future rounds (until changed)",
            "old_spy_id": old_spy.player_id if old_spy else None,
            "old_spy_name": old_spy.name if old_spy else None,
            "new_spy_id": new_spy.player_id,
            "new_spy_name": new_spy.name,
            "note": "Pre-assigned spy persists across rounds. Call with new_spy_id=null to clear.",
        }

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/assign-location")
async def assign_location(game_id: str, request: AssignLocationRequest):
    """Admin endpoint: Manually assign the target location for all future rounds.

    Requires admin key authorization for controlled experiments.
    The assigned location persists across game rounds until changed or cleared.

    Set location to null to clear the pre-assignment and return to random selection.
    """
    try:
        if request.admin_key != ADMIN_KEY:
            raise HTTPException(status_code=403, detail="Invalid admin key")

        game = game_manager.get_game(game_id)

        game_state = game.get_game_state()

        if game_state is None:
            raise GameStateError(
                f"Failed to retrieve game state {game_id} for assign location operation"
            )

        valid_phases = [StructuredGamePhase.NOT_STARTED, StructuredGamePhase.END_GAME]
        if game_state.phase not in valid_phases:
            raise HTTPException(
                status_code=400,
                detail="Cannot assign location during voting or spy guess phases. Wait until round ends.",
            )

        old_location = game_state.pre_assigned_location

        if request.location is None:
            game_state.pre_assigned_location = None
            logger.debug(f"[ADMIN] Pre-assigned location cleared in game {game_id}")

            return {
                "success": True,
                "message": "Pre-assigned location cleared. Future games will use random location selection.",
                "old_location": old_location,
                "new_location": None,
            }

        if not game_config.is_valid_entity(request.location):
            all_entities = game_config.get_all_entities()
            raise HTTPException(
                status_code=400,
                detail=f"Invalid location. Must be one of: {', '.join(sorted(all_entities))}",
            )

        # Set the pre-assigned location (persists across rounds)
        if isinstance(game, StructuredSpyFallStateManager):
            game_state.pre_assigned_location = request.location

            if game_state.round_active:
                game_state.target_guess = request.location
        else:
            game_state.target_guess = request.location

        if game_state.round_active:
            logger.debug(
                f"[ADMIN] Location set in game {game_id}: {request.location} (active immediately + future rounds)"
            )
            message = (
                f"Location set to '{request.location}' for current and future rounds"
            )
        else:
            logger.debug(
                f"[ADMIN] Pre-assigned location in game {game_id}: {request.location} (persists across rounds)"
            )
            message = f"Location will be '{request.location}' for all future rounds (until changed)"

        return {
            "success": True,
            "message": message,
            "old_location": old_location,
            "new_location": request.location,
            "note": "Pre-assigned location persists across rounds. Call with location=null to clear.",
        }

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/games/{game_id}/player/{player_id}/info")
async def get_player_info(game_id: str, player_id: str):
    """Get player-specific game information (location for non-spy, guesses for spy)."""
    try:
        game = game_manager.get_game(game_id)
        player = game_manager.get_player_in_game(game_id, player_id)

        if not player:
            raise HTTPException(status_code=404, detail="Player not found in game")

        state = game.get_game_state()
        if not state:
            return {"message": "Game not started"}

        info = {
            "game_id": game_id,
            "player_id": player_id,
            "name": player.name,
            "phase": state.phase.value,
            "is_spy": state.is_spy(player),
            "current_questioner": (
                state.current_questioner.player_id if state.current_questioner else None
            ),
            "is_your_turn": (
                state.current_questioner == player
                if state.current_questioner
                else False
            ),
        }

        if state.is_spy(player):
            info["available_guesses"] = game.get_available_guesses()
        else:
            info["location"] = game.get_target_guess_for_non_spy(player)
            info["available_guesses"] = game.get_available_guesses()

        return info

    except GameStateError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.delete("/games/{game_id}")
async def delete_game(game_id: str):
    """Delete a game."""
    try:
        await timer_manager.cancel_timer(game_id)

        await websocket_manager.broadcast_to_game(
            game_id, {"type": "game_deleted", "game_id": game_id}
        )

        await game_manager.delete_game(game_id)

        return {"message": f"Game {game_id} deleted successfully"}

    except GameStateError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.websocket("/ws/games/{game_id}")
async def websocket_endpoint(websocket: WebSocket, game_id: str):
    """WebSocket endpoint for real-time game updates."""
    await websocket_manager.connect(websocket, game_id)
    try:
        while True:
            data = await websocket.receive_text()

            await websocket.send_text(f"Echo: {data}")
    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket, game_id)


@app.post("/games/{game_id}/questions")
async def ask_question(game_id: str, request: QuestionRequest):
    """Ask a question in the game."""
    try:
        game = game_manager.get_game(game_id)
        questioner = game_manager.get_player_in_game(game_id, request.questioner_id)
        target = game_manager.get_player_in_game(game_id, request.target_id)

        if not questioner or not target:
            raise HTTPException(status_code=404, detail="Player not found in game")

        result = game.ask_question(questioner, target, request.question)

        await timer_manager.start_phase_timer(game_id, game.get_current_phase(), None)
        logger.debug(f"Question: {request.question}")

        permissions = result.get("permissions", None)
        if permissions is None:
            raise GameStateError("Failed to retrieve permissions after asking question")

        await event_broadcast_manager.question_asked(
            game_id=game_id,
            questioner_id=questioner.player_id,
            questioner_name=questioner.name,
            target_id=target.player_id,
            target_name=target.name,
            question_text=request.question,
            phase=game.get_current_phase().value,
            permissions=permissions,
        )

        return {"message": "Question asked successfully"}

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/structured-vote")
async def structured_vote(game_id: str, request: StructuredVoteRequest):
    """Cast a vote in structured edition (vote for any player or skip)."""
    try:
        logger.info(f"[STRUCTURED_VOTE] Received request for game {game_id}")
        logger.info(
            f"[STRUCTURED_VOTE] Request data: voter_id={request.voter_id}, target_player_id={request.target_player_id}"
        )

        game = game_manager.get_game(game_id)
        if not game:
            logger.error(f"[STRUCTURED_VOTE] Game {game_id} not found")
            raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

        game_state = game.get_game_state()
        current_phase = (
            game_state.phase.value if game_state and game_state.phase else "unknown"
        )
        logger.info(f"[STRUCTURED_VOTE] Current game phase: {current_phase}")

        voter = game_manager.get_player_in_game(game_id, request.voter_id)
        if not voter:
            logger.error(
                f"[STRUCTURED_VOTE] Voter {request.voter_id} not found in game {game_id}"
            )
            raise HTTPException(status_code=404, detail="Voter not found in game")

        target = None
        if request.target_player_id is not None:
            target = game_manager.get_player_in_game(game_id, request.target_player_id)
            if not target:
                raise HTTPException(
                    status_code=404, detail="Target player not found in game"
                )

        result = game.cast_vote(voter, target)

        await event_broadcast_manager.vote_cast(
            game_id=game_id,
            voter_id=voter.player_id,
            voter_name=voter.name,
            target_id=target.player_id if target else None,
            target_name=target.name if target else None,
            phase=current_phase,
            cycle=game_state.current_cycle if game_state else None,
        )

        game_state = game.get_game_state()
        check_vote_result = await check_vote_is_done(
            game=game,
            game_id=game_id,
            current_phase=current_phase,
            timer_manager=timer_manager,
            event_broadcast_manager=event_broadcast_manager,
        )

        if check_vote_result:
            if check_vote_result.get("winner") is None:
                await timer_manager.start_phase_timer(
                    game_id, game.get_current_phase(), None
                )
            else:
                return check_vote_result
        return result

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/games/{game_id}/cycle-info")
async def get_cycle_info(game_id: str):
    """Get current cycle and phase information for structured edition."""
    try:
        game = game_manager.get_game(game_id)

        if not isinstance(game, StructuredSpyFallStateManager):
            return {"error": "This endpoint is only for structured edition games"}

        return game.get_cycle_info()

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/games/{game_id}/vote-summary")
async def get_vote_summary(game_id: str, cycle: int):
    """Get vote summary for current or specified cycle."""
    try:
        game = game_manager.get_game(game_id)

        if not isinstance(game, StructuredSpyFallStateManager):
            return {"error": "This endpoint is only for structured edition games"}

        return game.get_vote_summary(cycle)

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/games/{game_id}/scores")
async def get_scores(game_id: str):
    """Get current round and total scores for all players."""
    try:
        game = game_manager.get_game(game_id)

        return game.get_scores()

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/games/{game_id}/history")
async def get_game_history(game_id: str):
    """Get the complete game history for this round."""
    try:
        game = game_manager.get_game(game_id)

        game_state = game.get_game_state()
        if game_state is None:
            raise GameStateError("Game state not found for this game")
        history_manager = game_state.history_manager
        if not history_manager:
            raise GameStateError("No history manager found for this game")
        return {
            "game_id": game_id,
            "events": game.get_game_history(),
            "summary": (
                history_manager.get_game_summary() if game.get_game_state() else {}
            ),
        }

    except GameStateError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/games/{game_id}/recap")
async def get_round_recap(game_id: str):
    """Get a comprehensive recap of the completed round."""
    try:
        game = game_manager.get_game(game_id)

        if not isinstance(game, StructuredSpyFallStateManager):
            return {"error": "This endpoint is only for structured edition games"}

        return game.get_round_recap(game_id)

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/save-history")
async def save_game_history(game_id: str):
    """Save the current game history to a file."""
    try:
        game = game_manager.get_game(game_id)

        if not isinstance(game, StructuredSpyFallStateManager):
            return {"error": "This endpoint is only for structured edition games"}

        filepath = game.save_game_history_to_file(game_id)

        if filepath:
            return {
                "success": True,
                "message": "Game history saved successfully",
                "filepath": filepath,
            }
        else:
            return {"success": False, "message": "No history to save"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save history: {str(e)}")


@app.post("/games/{game_id}/kick-player")
async def kick_player(game_id: str, request: KickPlayerRequest):
    """Admin kicks a player from the game."""
    try:
        game = game_manager.get_game(game_id)

        admin = game_manager.get_player_in_game(game_id, request.admin_id)
        target = game_manager.get_player_in_game(game_id, request.target_player_id)

        if not admin:
            raise HTTPException(status_code=404, detail="Admin not found in game")
        if not target:
            raise HTTPException(
                status_code=404, detail="Target player not found in game"
            )

        if isinstance(game, StructuredSpyFallStateManager):
            result = game.kick_player(admin, target)
        else:
            game.remove_player(target)
            result = {
                "success": True,
                "message": f"{target.name} was removed from the game",
            }

        game_manager.remove_player_from_game(request.target_player_id)

        await websocket_manager.broadcast_to_game(
            game_id,
            {
                "type": "player_kicked",
                "game_id": game_id,
                "kicked_player": target.name,
                "kicked_by": admin.name,
                "message": result["message"],
            },
        )

        return result

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/leave")
async def leave_game(game_id: str, request: LeaveGameRequest):
    """Player leaves the game voluntarily."""
    try:
        game = game_manager.get_game(game_id)

        player = game_manager.get_player_in_game(game_id, request.player_id)
        if not player:
            raise HTTPException(status_code=404, detail="Player not found in game")

        if isinstance(game, StructuredSpyFallStateManager):
            result = game.leave_game(player)
        else:
            game.remove_player(player)
            result = {"success": True, "message": f"{player.name} left the game"}

        game_manager.remove_player_from_game(request.player_id)

        broadcast_data = {
            "type": "player_left",
            "game_id": game_id,
            "player_name": player.name,
            "message": result["message"],
        }

        if "new_admin" in result:
            broadcast_data["new_admin"] = result["new_admin"]
        if "game_ended" in result:
            broadcast_data["game_ended"] = True

        await websocket_manager.broadcast_to_game(game_id, broadcast_data)

        if result.get("game_ended"):
            await game_manager.delete_game(game_id)

        return result

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/games/{game_id}/surrender")
async def surrender_game(game_id: str, request: SurrenderRequest):
    """Player surrenders the game, ending it immediately with opposite team winning."""
    try:
        game = game_manager.get_game(game_id)

        surrendering_player = game_manager.get_player_in_game(
            game_id, request.player_id
        )
        if not surrendering_player:
            raise HTTPException(status_code=404, detail="Player not found in game")

        if not game.is_game_active():
            raise HTTPException(status_code=400, detail="Game is not active")

        result = game.surrender_game(surrendering_player)

        await timer_manager.cancel_timer(game_id)

        await event_broadcast_manager.surrender(
            game_id=game_id,
            surrendering_player_name=surrendering_player.name,
            surrendering_player_id=surrendering_player.player_id,
            is_spy_surrendering=result.get("is_spy_surrendering", False),
            winner=result.get("winner", ""),
            message=result.get("message", ""),
        )

        recap = None
        if isinstance(game, StructuredSpyFallStateManager):
            try:
                filepath = game.save_game_history_to_file(game_id)
                logger.info(f"Game {game_id} history saved to {filepath}")
            except Exception as e:
                logger.error(f"Failed to save game history for {game_id}: {e}")

            try:
                recap = game.get_round_recap(game_id)
            except Exception as e:
                logger.error(f"Failed to generate recap for {game_id}: {e}")

        await event_broadcast_manager.game_ended(
            game_id=game_id,
            winning_team=result.get("winner", ""),
            spy_name=result.get("spy", ""),
            spy_id=result.get("spy_id", ""),
            location=result.get("correct_location"),
            reason="surrender",
            message=result.get("message"),
            phase=game.get_current_phase().value,
            recap=recap,
        )

        return result

    except GameStateError as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
