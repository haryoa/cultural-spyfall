"""WebSocket client for real-time game updates from FastAPI backend."""

import asyncio
import json
import logging
from typing import Any, Callable, Dict, Optional

import websockets
from config import Config

logger = logging.getLogger(__name__)


class GameWebSocketClient:
    """WebSocket client for receiving real-time game updates."""

    def __init__(self, game_id: str, event_handler: Callable[[Dict[str, Any]], None]):
        """Initialize WebSocket client.

        Args:
            game_id: The game ID to connect to
            event_handler: Callback function for handling events
        """
        self.game_id = game_id
        self.event_handler = event_handler
        self.websocket: Optional[websockets.WebSocketServerProtocol] = None
        self.connection_task: Optional[asyncio.Task] = None
        self.is_connected = False

        self.ws_url = f"{Config.FASTAPI_WS_URL}/ws/games/{game_id}"

    async def connect(self):
        """Connect to the WebSocket and start listening for events."""
        if self.connection_task and not self.connection_task.done():
            return

        self.connection_task = asyncio.create_task(self._connection_loop())

    async def disconnect(self):
        """Disconnect from the WebSocket."""
        if self.connection_task:
            self.connection_task.cancel()
            try:
                await self.connection_task
            except asyncio.CancelledError:
                pass

        if self.websocket:
            await self.websocket.close()
            self.websocket = None

        self.is_connected = False

    async def _connection_loop(self):
        """Main connection loop with automatic reconnection."""
        reconnect_delay = 1
        max_reconnect_delay = 30

        while True:
            try:
                logger.info(f"Connecting to WebSocket: {self.ws_url}")

                async with websockets.connect(self.ws_url) as websocket:
                    self.websocket = websocket
                    self.is_connected = True
                    reconnect_delay = 1

                    logger.info(f"Connected to game {self.game_id} WebSocket")

                    async for message in websocket:
                        try:
                            event_data = json.loads(message)
                            logger.debug(f"Received WebSocket event: {event_data}")

                            await self._handle_event(event_data)

                        except json.JSONDecodeError as e:
                            logger.error(f"Failed to parse WebSocket message: {e}")
                        except Exception as e:
                            logger.error(f"Error handling WebSocket event: {e}")

            except websockets.exceptions.ConnectionClosed:
                logger.warning(f"WebSocket connection closed for game {self.game_id}")
                self.is_connected = False

            except Exception as e:
                logger.error(f"WebSocket connection error for game {self.game_id}: {e}")
                self.is_connected = False

            logger.info(f"Reconnecting to WebSocket in {reconnect_delay} seconds...")
            await asyncio.sleep(reconnect_delay)

            reconnect_delay = min(reconnect_delay * 2, max_reconnect_delay)

    async def _handle_event(self, event_data: Dict[str, Any]):
        """Handle incoming WebSocket events.

        Args:
            event_data: The event data from WebSocket
        """
        try:
            if asyncio.iscoroutinefunction(self.event_handler):
                await self.event_handler(self.game_id, event_data)
            else:
                self.event_handler(self.game_id, event_data)

        except Exception as e:
            logger.error(f"Error in event handler: {e}")

    async def send_message(self, message: Dict[str, Any]):
        """Send a message to the WebSocket (if needed).

        Args:
            message: Message to send
        """
        if self.websocket and self.is_connected:
            try:
                await self.websocket.send(json.dumps(message))
            except Exception as e:
                logger.error(f"Failed to send WebSocket message: {e}")
        else:
            logger.warning("Cannot send message: WebSocket not connected")


class WebSocketManager:
    """Manages multiple WebSocket connections for different games."""

    def __init__(self):
        """Initialize the WebSocket manager."""
        self.connections: Dict[str, GameWebSocketClient] = {}

    async def connect_to_game(
        self, game_id: str, event_handler: Callable[[Dict[str, Any]], None]
    ):
        """Connect to a game's WebSocket.

        Args:
            game_id: The game ID
            event_handler: Event handler function
        """
        if game_id in self.connections:
            await self.disconnect_from_game(game_id)

        client = GameWebSocketClient(game_id, event_handler)
        self.connections[game_id] = client
        await client.connect()

        return client

    async def disconnect_from_game(self, game_id: str):
        """Disconnect from a game's WebSocket.

        Args:
            game_id: The game ID
        """
        if game_id in self.connections:
            await self.connections[game_id].disconnect()
            del self.connections[game_id]

    async def disconnect_all(self):
        """Disconnect from all WebSockets."""
        for game_id in list(self.connections.keys()):
            await self.disconnect_from_game(game_id)

    def get_connection(self, game_id: str) -> Optional[GameWebSocketClient]:
        """Get WebSocket connection for a game.

        Args:
            game_id: The game ID

        Returns:
            WebSocket client or None if not connected
        """
        return self.connections.get(game_id)

    def is_connected_to_game(self, game_id: str) -> bool:
        """Check if connected to a game's WebSocket.

        Args:
            game_id: The game ID

        Returns:
            True if connected, False otherwise
        """
        client = self.connections.get(game_id)
        return client is not None and client.is_connected
