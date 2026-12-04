import asyncio
import json
import logging
from typing import Set
from fastapi import WebSocket

logger = logging.getLogger("app.utils.notifier")

class ConnectionManager:
    """
    Manages active WebSocket connections from the frontend surveillance dashboard.
    Broadcasts real-time alerts, review updates, and zone tier transitions.
    """
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.loop = asyncio.get_running_loop()
        self.active_connections.add(websocket)
        logger.info(f"WebSocket client connected. Total clients: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"WebSocket client disconnected. Total clients: {len(self.active_connections)}")

    async def broadcast_json(self, message: dict):
        if not self.active_connections:
            return
        payload = json.dumps(message)
        dead_connections = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(payload)
            except Exception as e:
                logger.warning(f"Error sending message to websocket client: {e}")
                dead_connections.append(connection)

        for dead in dead_connections:
            self.disconnect(dead)

    def broadcast_sync(self, message: dict):
        """Thread-safe synchronous wrapper for background jobs."""
        try:
            loop = self.loop
            if loop is None or loop.is_closed():
                return
            asyncio.run_coroutine_threadsafe(self.broadcast_json(message), loop)
        except Exception:
            logger.exception("Failed to schedule WebSocket broadcast")


ws_manager = ConnectionManager()
