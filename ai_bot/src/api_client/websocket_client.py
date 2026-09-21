"""WebSocket client for real-time communication with backend."""

import asyncio
import json
import logging
from typing import Any, Callable, Dict, Optional

import websockets
from config import Config

logger = logging.getLogger(__name__)


class WebSocketClient:
    """WebSocket client for real-time game events."""

    def __init__(self, event_handler: Optional[Callable[[Dict[str, Any]], Any]] = None):
        """Initialize WebSocket client.

        Args:
            event_handler: Function to handle incoming events
        """
        self.ws_url = Config.WEBSOCKET_URL
        self.websocket: Optional[websockets.WebSocketServerProtocol] = None
        self.event_handler = event_handler
        self.running = False
        self.game_id: Optional[str] = None
        self.player_id: Optional[str] = None

        self._recv_lock = asyncio.Lock()

    async def connect(self, game_id: str, player_id: str):
        """Connect to the WebSocket and subscribe to game events.

        Args:
            game_id: Game ID to subscribe to
            player_id: Player ID for identification
        """
        self.game_id = game_id
        self.player_id = player_id

        try:
            ws_url = f"{self.ws_url}/games/{game_id}"
            logger.info(f"Connecting to WebSocket: {ws_url}")

            # If already connected/listening, disconnect first to avoid duplicate receivers
            if self.running or self.websocket:
                logger.info(
                    "WebSocket already connected - disconnecting previous connection before reconnecting"
                )
                try:
                    await self.disconnect()
                except Exception:
                    logger.exception(
                        "Error while disconnecting previous WebSocket connection"
                    )

            self.websocket = await websockets.connect(ws_url)
            self.running = True

            asyncio.create_task(self._listen())

            logger.info(f"Connected to WebSocket for game {game_id}")

        except Exception as e:
            logger.error(f"Failed to connect to WebSocket: {e}")
            raise

    async def disconnect(self):
        """Disconnect from WebSocket."""
        self.running = False
        if self.websocket:
            await self.websocket.close()
            self.websocket = None
            logger.info("Disconnected from WebSocket")

    async def _listen(self):
        """Listen for WebSocket messages."""
        try:
            while self.running and self.websocket:
                try:
                    async with self._recv_lock:
                        message = await self.websocket.recv()

                        data = json.loads(message)

                        logger.debug(f"Received WebSocket message: {data}")

                        if self.event_handler:
                            try:
                                if asyncio.iscoroutinefunction(self.event_handler):
                                    await self.event_handler(data)
                                else:
                                    # Run sync handler in thread executor to avoid blocking
                                    loop = asyncio.get_running_loop()
                                    await loop.run_in_executor(
                                        None, self.event_handler, data
                                    )
                            except Exception as e:
                                logger.error(f"Event handler raised an exception: {e}")

                except websockets.exceptions.ConnectionClosed:
                    logger.warning("WebSocket connection closed")
                    break
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse WebSocket message: {e}")
                except Exception as e:
                    logger.error(f"Error handling WebSocket message: {e}")

        except Exception as e:
            logger.error(f"WebSocket listener error: {e}")
        finally:
            self.running = False

    async def send_message(self, message: Dict[str, Any]):
        """Send a message through WebSocket.

        Args:
            message: Message to send
        """
        if not self.websocket:
            logger.error("WebSocket not connected")
            return

        try:
            await self.websocket.send(json.dumps(message))
            logger.debug(f"Sent WebSocket message: {message}")
        except Exception as e:
            logger.error(f"Failed to send WebSocket message: {e}")

    @property
    def is_connected(self) -> bool:
        """Check if WebSocket is connected."""
        return self.websocket is not None and self.running
