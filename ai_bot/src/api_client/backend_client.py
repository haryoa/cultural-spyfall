"""Backend API client for communicating with SpyFall backend."""

import logging
from typing import Any, Dict, Optional

import aiohttp
from config import Config

logger = logging.getLogger(__name__)


class BackendClient:
    """Client for communicating with the SpyFall backend API."""

    def __init__(self):
        """Initialize the backend client."""
        self.base_url = Config.BACKEND_URL
        self.session: Optional[aiohttp.ClientSession] = None

    async def start(self):
        """Start the HTTP session."""
        if not self.session:
            self.session = aiohttp.ClientSession()
            logger.info(f"Backend client started, connecting to {self.base_url}")

    async def close(self):
        """Close the HTTP session."""
        if self.session:
            await self.session.close()
            self.session = None
            logger.info("Backend client closed")

    async def health_check(self) -> Dict[str, Any]:
        """Check backend health."""
        async with self.session.get(f"{self.base_url}/") as response:
            return await response.json()

    async def create_game(
        self,
        creator_player_id: str,
        game_id: Optional[str] = None,
        game_mode: str = "structured",
        creator_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a new game.

        Args:
            creator_player_id: Player ID creating the game
            game_id: Optional custom game ID
            game_mode: Game mode (default: 'structured' for Structured Edition)
            creator_name: Optional display name for the creator
        """
        data = {"creator_player_id": creator_player_id, "game_mode": game_mode}
        if game_id:
            data["game_id"] = game_id
        if creator_name:
            data["creator_name"] = creator_name
        async with self.session.post(f"{self.base_url}/games", json=data) as response:
            return await response.json()

    async def add_player(
        self, game_id: str, player_id: str, name: str, user_type: str = "ai_user"
    ) -> Dict[str, Any]:
        """Add a player to a game."""
        data = {"player_id": player_id, "name": name, "user_type": user_type}
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/players", json=data
        ) as response:
            return await response.json()

    async def start_game(self, game_id: str) -> Dict[str, Any]:
        """Start the game."""
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/start"
        ) as response:
            return await response.json()

    async def ask_question(
        self, game_id: str, questioner_id: str, target_id: str, question: str
    ) -> Dict[str, Any]:
        """Ask a question to another player."""
        data = {
            "questioner_id": questioner_id,
            "target_id": target_id,
            "question": question,
        }
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/questions", json=data
        ) as response:
            return await response.json()

    async def answer_question(
        self, game_id: str, answerer_id: str, answer: str
    ) -> Dict[str, Any]:
        """Answer a question."""
        data = {"answerer_id": answerer_id, "answer": answer}
        url = f"{self.base_url}/games/{game_id}/answers"
        logger.debug(f"POST {url} with data: {data}")

        if not self.session:
            raise Exception("HTTP session not initialized. Call start() first.")

        async with self.session.post(url, json=data) as response:
            logger.debug(f"Response status: {response.status}")
            result = await response.json()
            logger.debug(f"Response data: {result}")

            if response.status >= 400:
                logger.error(
                    f"Answer question failed - HTTP {response.status}: {result}"
                )
                raise Exception(f"HTTP {response.status}: {result}")

            return result

    async def cast_structured_vote(
        self, game_id: str, voter_id: str, target_player_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Cast a vote in the current accusation round.

        Args:
            game_id: Game ID
            voter_id: Player ID casting the vote
            target_player_id: Player ID being accused (None to skip vote)
        """
        data = {"voter_id": voter_id, "target_player_id": target_player_id}
        logger.info(
            f"[AI_VOTE] Sending structured vote: game_id={game_id}, data={data}"
        )
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/structured-vote", json=data
        ) as response:
            response_data = await response.json()
            logger.info(
                f"[AI_VOTE] Response status: {response.status}, data: {response_data}"
            )
            if response.status != 200:
                logger.error(
                    f"[AI_VOTE] Vote failed with status {response.status}: {response_data}"
                )
            return response_data

    async def spy_guess_location(
        self, game_id: str, spy_id: str, guess: str
    ) -> Dict[str, Any]:
        """Spy attempts to guess the location."""
        data = {"spy_id": spy_id, "guess": guess}
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/spy-guess", json=data
        ) as response:
            return await response.json()

    async def skip_spy_guess(self, game_id: str, spy_id: str) -> Dict[str, Any]:
        """Spy skips guessing the location."""
        data = {"player_id": spy_id}
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/skip-spy-guess", json=data
        ) as response:
            return await response.json()

    async def get_game_state(self, game_id: str) -> Dict[str, Any]:
        """Get current game state."""
        async with self.session.get(
            f"{self.base_url}/games/{game_id}/state"
        ) as response:
            return await response.json()

    async def get_player_info(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Get player-specific information."""
        if not self.session:
            raise Exception("HTTP session not initialized. Call start() first.")

        async with self.session.get(
            f"{self.base_url}/games/{game_id}/player/{player_id}/info"
        ) as response:
            result = await response.json()

            if response.status >= 400:
                logger.error(
                    f"Get player info failed - HTTP {response.status}: {result}"
                )
                raise Exception(f"HTTP {response.status}: {result}")

            return result

    async def get_permissions(self, game_id: str) -> Dict[str, Any]:
        """Get current game permissions."""
        if not self.session:
            raise Exception("HTTP session not initialized. Call start() first.")

        async with self.session.get(
            f"{self.base_url}/games/{game_id}/permissions"
        ) as response:
            result = await response.json()

            if response.status >= 400:
                logger.error(
                    f"Get permissions failed - HTTP {response.status}: {result}"
                )
                raise Exception(f"HTTP {response.status}: {result}")

            return result

    async def remove_player(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Remove a player from a game."""
        async with self.session.delete(
            f"{self.base_url}/games/{game_id}/players/{player_id}"
        ) as response:
            return await response.json()

    async def list_games(self) -> Dict[str, Any]:
        """List all active games."""
        async with self.session.get(f"{self.base_url}/games") as response:
            return await response.json()

    async def get_game_history(self, game_id: str) -> Dict[str, Any]:
        """Get complete game history from backend.

        Args:
            game_id: Game ID

        Returns:
            Dict with 'events' (list of game events) and 'summary' (game summary)
        """
        async with self.session.get(
            f"{self.base_url}/games/{game_id}/history"
        ) as response:
            return await response.json()

    async def get_round_recap(self, game_id: str) -> Dict[str, Any]:
        """Get comprehensive recap of completed round.

        Args:
            game_id: Game ID

        Returns:
            Dict with round recap information including Q&A summary, voting results, etc.
        """
        async with self.session.get(
            f"{self.base_url}/games/{game_id}/recap"
        ) as response:
            return await response.json()

    async def assign_spy(
        self, game_id: str, player_id: Optional[str], admin_key: str
    ) -> Dict[str, Any]:
        """Admin command: Assign a specific player as spy (or clear with None).

        Args:
            game_id: Game ID
            player_id: Player ID to assign as spy, or None to clear assignment
            admin_key: Admin authorization key

        Returns:
            Dict with success status and spy assignment details
        """
        data = {"new_spy_id": player_id, "admin_key": admin_key}
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/assign-spy", json=data
        ) as response:
            result = await response.json()
            if response.status >= 400:
                logger.error(f"Assign spy failed - HTTP {response.status}: {result}")
                raise Exception(
                    f"HTTP {response.status}: {result.get('detail', result)}"
                )
            return result

    async def assign_location(
        self, game_id: str, location: Optional[str], admin_key: str
    ) -> Dict[str, Any]:
        """Admin command: Assign a specific location/entity (or clear with None).

        Args:
            game_id: Game ID
            location: Entity to assign, or None to clear assignment
            admin_key: Admin authorization key

        Returns:
            Dict with success status and location assignment details
        """
        data = {"location": location, "admin_key": admin_key}
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/assign-location", json=data
        ) as response:
            result = await response.json()
            if response.status >= 400:
                logger.error(
                    f"Assign location failed - HTTP {response.status}: {result}"
                )
                raise Exception(
                    f"HTTP {response.status}: {result.get('detail', result)}"
                )
            return result

    async def delete_game(self, game_id: str) -> Dict[str, Any]:
        """Admin command: Delete a game completely.

        Args:
            game_id: Game ID to delete

        Returns:
            Dict with success status
        """
        async with self.session.delete(f"{self.base_url}/games/{game_id}") as response:
            return await response.json()

    async def surrender(self, game_id: str, player_id: str) -> Dict[str, Any]:
        """Surrender the game on behalf of a player."""
        data = {"player_id": player_id}
        async with self.session.post(
            f"{self.base_url}/games/{game_id}/surrender", json=data
        ) as response:
            response.raise_for_status()
            return await response.json()
