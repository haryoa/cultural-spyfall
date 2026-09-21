from asyncio.log import logger
from typing import TYPE_CHECKING

from src.api.event_manager import EventMessageBroadcastManager
from src.game.structured_state_manager import (
    StructuredSpyFallStateManager,
)

if TYPE_CHECKING:
    from .timer_manager import GameTimerManager


async def tally_votes_for_game(
    game: StructuredSpyFallStateManager,
    game_id: str,
    current_phase: str,
    timer_manager: "GameTimerManager",
    event_broadcast_manager: EventMessageBroadcastManager,
):

    vote_summary = game.get_vote_summary()

    game_state = game.get_game_state()

    tally_result = game.tally_votes()

    tally_result["vote_breakdown"] = vote_summary

    await timer_manager.cancel_timer(game_id)

    await event_broadcast_manager.structured_votes_tallied(
        game_id=game_id,
        results=tally_result,
        vote_breakdown=vote_summary,
        auto_tally=True,
        phase=current_phase,
        cycle=game_state.current_cycle if game_state else None,
    )

    if tally_result.get("winner"):
        try:
            filepath = game.save_game_history_to_file(game_id)
            logger.info(f"Game {game_id} history saved to {filepath}")
        except Exception as e:
            logger.error(f"Failed to save game history for {game_id}: {e}")

        recap = game.get_round_recap(game_id)

        await event_broadcast_manager.game_ended(
            game_id=game_id,
            winning_team=tally_result.get("winner"),
            spy_name=tally_result.get("spy"),
            spy_id=tally_result.get("spy_id"),
            location=tally_result.get("location"),
            reason="vote_result",
            message=tally_result.get("message"),
            phase=game_state.phase.value,
            recap=recap,
        )

    elif not tally_result.get("majority_voted", False):
        await event_broadcast_manager.vote_no_majority(
            game_id=game_id,
            phase=game_state.phase.value,
            cycle=game_state.current_cycle,
            message="No majority reached, continuing to next cycle",
            permissions=game.get_permissions_info(),
        )

    return tally_result


async def check_vote_is_done(
    game: StructuredSpyFallStateManager,
    game_id: str,
    current_phase: str,
    timer_manager: "GameTimerManager",
    event_broadcast_manager: EventMessageBroadcastManager,
) -> dict | None:
    """Check if all players have voted in structured vote phase. If so, tally votes and broadcast results."""
    game_state = game.get_game_state()
    if game_state:
        total_players = game_state.num_players()

        current_cycle_votes = game_state.votes.get(game_state.current_cycle, {})
        votes_cast = len(current_cycle_votes)

        logger.debug(f"[STRUCTURED_VOTE] Votes cast: {votes_cast}/{total_players}")
        logger.debug(f"[STRUCTURED_VOTE] Current cycle: {game_state.current_cycle}")
        logger.debug(
            f"[STRUCTURED_VOTE] Voters: {[v.player_id for v in current_cycle_votes.keys()]}"
        )

        if votes_cast >= total_players:
            logger.debug("[STRUCTURED_VOTE] All players have voted - auto-tallying")

            tally_result = await tally_votes_for_game(
                game=game,
                game_id=game_id,
                current_phase=current_phase,
                timer_manager=timer_manager,
                event_broadcast_manager=event_broadcast_manager,
            )
            return tally_result
        else:
            logger.debug(
                f"[STRUCTURED_VOTE] Not all players have voted yet - {votes_cast}/{total_players}"
            )
            return None
