"""FastAPI client for Discord bot communication."""

import logging
from typing import Any, Dict, List, Optional

import aiohttp
from config import Config

logger = logging.getLogger(__name__)


class FastAPIClient:
    """Client for communicating with FastAPI backend."""

    def __init__(self):
        """Initialize the API client."""
        self.base_url = Config.FASTAPI_BASE_URL
        self.session: Optional[aiohttp.ClientSession] = None

    async def start(self):
        """Initialize the HTTP session."""
        self.session = aiohttp.ClientSession()

    async def close(self):
        """Close the HTTP session."""
        if self.session:
            await self.session.close()

    async def _request(self, method: str, endpoint: str, **kwargs) -> Dict[str, Any]:
        """Make HTTP request to FastAPI backend.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint path
            **kwargs: Additional arguments for aiohttp request

        Returns:
            JSON response data

        Raises:
            aiohttp.ClientError: If request fails
        """
        if not self.session:
            await self.start()

        url = f"{self.base_url}{endpoint}"

        try:
            async with self.session.request(method, url, **kwargs) as response:
                if response.content_type == "application/json":
                    data = await response.json()
                else:
                    data = {"message": await response.text()}

                if response.status >= 400:
                    logger.error(
                        f"API request failed: {method} {url} - {response.status}: {data}"
                    )
                    raise aiohttp.ClientResponseError(
                        request_info=response.request_info,
                        history=response.history,
                        status=response.status,
                        message=data.get("detail", str(data)),
                    )

                return data

        except aiohttp.ClientError as e:
            logger.error(f"API request error: {method} {url} - {e}")
            raise

    async def create_game(
        self,
        creator_id: str,
        creator_name: Optional[str] = None,
        game_id: Optional[str] = None,
        game_mode: str = "structured",
    ) -> Dict[str, Any]:
        """Create a new game.

        Args:
            creator_id: ID of the creator
            creator_name: Display name of the creator
            game_id: Optional custom game ID
            game_mode: Game mode - "classic" or "structured" (default)
        """
        payload = {"creator_player_id": creator_id, "game_mode": game_mode}
        if creator_name:
            payload["creator_name"] = creator_name
        if game_id:
            payload["game_id"] = game_id

        return await self._request("POST", "/games", json=payload)

    async def get_game(self, game_id: str) -> Dict[str, Any]:
        """Get game information."""
        return await self._request("GET", f"/games/{game_id}")

    async def get_game_state(self, game_id: str) -> Dict[str, Any]:
        """Get full game state."""
        return await self._request("GET", f"/games/{game_id}/state")

    async def get_permissions(self, game_id: str) -> Dict[str, Any]:
        """Get current permissions - who can perform what actions."""
        return await self._request("GET", f"/games/{game_id}/permissions")

    async def delete_game(self, game_id: str) -> Dict[str, Any]:
        """Delete a game."""
        return await self._request("DELETE", f"/games/{game_id}")

    async def start_game(self, game_id: str) -> Dict[str, Any]:
        """Start a game."""
        return await self._request("POST", f"/games/{game_id}/start")

    async def add_player(
        self, game_id: str, player_id: str, name: str, user_type: str = "discord_user"
    ) -> Dict[str, Any]:
        """Add a player to a game."""
        payload = {"player_id": player_id, "name": name, "user_type": user_type}
        return await self._request("POST", f"/games/{game_id}/players", json=payload)

    async def remove_player(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Remove a player from a game."""
        return await self._request("DELETE", f"/games/{game_id}/players/{player_id}")

    async def get_player_info(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Get player-specific game information."""
        return await self._request("GET", f"/games/{game_id}/player/{player_id}/info")

    async def ask_question(
        self, game_id: str, questioner_id: str, target_id: str, question: str
    ) -> Dict[str, Any]:
        """Ask a question in the game."""
        payload = {
            "questioner_id": questioner_id,
            "target_id": target_id,
            "question": question,
        }
        return await self._request("POST", f"/games/{game_id}/questions", json=payload)

    async def answer_question(
        self, game_id: str, answerer_id: str, answer: str
    ) -> Dict[str, Any]:
        """Answer a question in the game."""
        payload = {"answerer_id": answerer_id, "answer": answer}
        return await self._request("POST", f"/games/{game_id}/answers", json=payload)

    async def tally_votes(self, game_id: str) -> Dict[str, Any]:
        """Tally votes and determine result."""
        return await self._request("POST", f"/games/{game_id}/tally-votes")

    async def spy_guess_location(
        self, game_id: str, spy_id: str, guess: str
    ) -> Dict[str, Any]:
        """Spy attempts to guess the location."""
        payload = {"spy_id": spy_id, "guess": guess}
        return await self._request("POST", f"/games/{game_id}/spy-guess", json=payload)

    async def skip_spy_guess(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Skip the spy guess phase (spy only)."""
        payload = {"player_id": player_id}
        return await self._request(
            "POST", f"/games/{game_id}/skip-spy-guess", json=payload
        )

    async def assign_spy(
        self, game_id: str, admin_key: str, new_spy_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Admin endpoint: Manually assign a player as the spy.

        Args:
            game_id: The game ID
            admin_key: Admin authorization key (shown in backend startup logs)
            new_spy_id: Player ID to make the spy, or None to clear pre-assignment

        Returns:
            Dict with success status and spy reassignment info
        """
        payload = {"admin_key": admin_key, "new_spy_id": new_spy_id}
        return await self._request("POST", f"/games/{game_id}/assign-spy", json=payload)

    async def assign_location(
        self, game_id: str, admin_key: str, location: Optional[str] = None
    ) -> Dict[str, Any]:
        """Admin endpoint: Manually assign the target location.

        Args:
            game_id: The game ID
            admin_key: Admin authorization key (shown in backend startup logs)
            location: Location name to use, or None to clear pre-assignment

        Returns:
            Dict with success status and location assignment info
        """
        payload = {"admin_key": admin_key, "location": location}
        return await self._request(
            "POST", f"/games/{game_id}/assign-location", json=payload
        )

    async def structured_vote(
        self, game_id: str, voter_id: str, target_player_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Cast a structured edition vote (vote for any player or skip)."""
        payload = {
            "voter_id": voter_id,
            "target_player_id": target_player_id,
        }
        return await self._request(
            "POST", f"/games/{game_id}/structured-vote", json=payload
        )

    async def structured_tally_votes(self, game_id: str) -> Dict[str, Any]:
        """Tally structured edition votes and determine result."""
        return await self._request("POST", f"/games/{game_id}/structured-tally-votes")

    async def get_cycle_info(self, game_id: str) -> Dict[str, Any]:
        """Get current cycle and phase information for structured edition."""
        return await self._request("GET", f"/games/{game_id}/cycle-info")

    async def get_vote_summary(
        self, game_id: str, cycle: Optional[int] = None
    ) -> Dict[str, Any]:
        """Get vote summary for current or specified cycle."""
        params = {}
        if cycle is not None:
            params["cycle"] = cycle
        return await self._request(
            "GET", f"/games/{game_id}/vote-summary", params=params
        )

    async def get_scores(self, game_id: str) -> Dict[str, Any]:
        """Get current round and total scores for all players."""
        return await self._request("GET", f"/games/{game_id}/scores")

    async def kick_player(
        self, game_id: str, admin_id: str, target_player_id: str
    ) -> Dict[str, Any]:
        """Admin kicks a player from the game."""
        payload = {"admin_id": admin_id, "target_player_id": target_player_id}
        return await self._request(
            "POST", f"/games/{game_id}/kick-player", json=payload
        )

    async def leave_game(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Player leaves the game voluntarily."""
        payload = {"player_id": player_id}
        return await self._request("POST", f"/games/{game_id}/leave", json=payload)

    async def surrender(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Player surrenders the game, ending it immediately."""
        payload = {"player_id": player_id}
        return await self._request("POST", f"/games/{game_id}/surrender", json=payload)

    async def get_recap(self, game_id: str) -> Dict[str, Any]:
        """Get a comprehensive recap of the completed round."""
        return await self._request("GET", f"/games/{game_id}/recap")

    async def get_game_history(self, game_id: str) -> Dict[str, Any]:
        """Get the complete game history for this round."""
        return await self._request("GET", f"/games/{game_id}/history")

    async def list_games(self) -> List[str]:
        """List all active games."""
        return await self._request("GET", "/games")

    async def health_check(self) -> Dict[str, Any]:
        """Check if FastAPI backend is running."""
        return await self._request("GET", "/")
