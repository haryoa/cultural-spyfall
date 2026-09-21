"""WebSocket manager for real-time game updates.

This module handles WebSocket connections for broadcasting game events
to connected Discord bots and other clients.
"""

import logging

logger = logging.getLogger(__name__)

import json
from typing import Dict, List

from fastapi import WebSocket


class WebSocketManager:
    """Manages WebSocket connections for real-time game updates."""

    def __init__(self):
        """Initialize the WebSocket manager."""

        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, game_id: str):
        """Connect a WebSocket to a game.

        Args:
            websocket: The WebSocket connection
            game_id: The game ID to connect to
        """
        await websocket.accept()

        if game_id not in self.active_connections:
            self.active_connections[game_id] = []

        self.active_connections[game_id].append(websocket)

        await websocket.send_text(
            json.dumps(
                {
                    "type": "connection_established",
                    "game_id": game_id,
                    "message": f"Connected to game {game_id}",
                }
            )
        )

    def disconnect(self, websocket: WebSocket, game_id: str):
        """Disconnect a WebSocket from a game.

        Args:
            websocket: The WebSocket connection to disconnect
            game_id: The game ID to disconnect from
        """
        if game_id in self.active_connections:
            try:
                self.active_connections[game_id].remove(websocket)

                if not self.active_connections[game_id]:
                    del self.active_connections[game_id]
            except ValueError:
                pass

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """Send a message to a specific WebSocket.

        Args:
            message: The message to send
            websocket: The target WebSocket
        """
        try:
            await websocket.send_text(json.dumps(message))
        except Exception as e:
            logger.debug(f"Error sending personal message: {e}")

    async def broadcast_to_game(self, game_id: str, message: dict):
        """Broadcast a message to all WebSockets connected to a game.

        Args:
            game_id: The game ID to broadcast to
            message: The message to broadcast
        """
        if game_id not in self.active_connections:
            logger.debug(
                f"[WS] No active connections for game {game_id} - cannot broadcast {message.get('type', 'unknown')}"
            )
            return

        # Get list of connections to avoid modification during iteration
        connections = self.active_connections[game_id].copy()
        logger.debug(
            f"[WS] Broadcasting {message.get('type', 'unknown')} to {len(connections)} connection(s) for game {game_id}"
        )

        failed_connections = []

        for connection in connections:
            try:
                await connection.send_text(json.dumps(message))
                logger.debug(
                    f"[WS] Successfully sent {message.get('type', 'unknown')} to connection"
                )
            except Exception as e:
                logger.debug(f"[WS] Error broadcasting to connection: {e}")
                failed_connections.append(connection)

        for failed_connection in failed_connections:
            self.disconnect(failed_connection, game_id)

    async def broadcast_to_all(self, message: dict):
        """Broadcast a message to all connected WebSockets.

        Args:
            message: The message to broadcast
        """
        for game_id in list(self.active_connections.keys()):
            await self.broadcast_to_game(game_id, message)

    def get_connection_count(self, game_id: str) -> int:
        """Get the number of active connections for a game.

        Args:
            game_id: The game ID

        Returns:
            Number of active connections
        """
        return len(self.active_connections.get(game_id, []))

    def get_total_connections(self) -> int:
        """Get the total number of active connections across all games.

        Returns:
            Total number of active connections
        """
        return sum(len(connections) for connections in self.active_connections.values())

    def list_connected_games(self) -> List[str]:
        """List all game IDs with active connections.

        Returns:
            List of game IDs with active WebSocket connections
        """
        return list(self.active_connections.keys())


websocket_manager = WebSocketManager()
