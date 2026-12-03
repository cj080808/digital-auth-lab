import asyncio
from collections import defaultdict
from collections.abc import Callable

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, dict[WebSocket, Callable[[], bool]]] = defaultdict(dict)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, websocket: WebSocket, authorized: Callable[[], bool]) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[user_id][websocket] = authorized

    async def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections[user_id].pop(websocket, None)
            if not self._connections[user_id]:
                self._connections.pop(user_id, None)

    async def send_user(self, user_id: int, message: dict) -> None:
        async with self._lock:
            connections = tuple(self._connections.get(user_id, {}).items())
        for websocket, authorized in connections:
            if not authorized():
                continue
            try:
                await websocket.send_json(message)
            except (WebSocketDisconnect, RuntimeError, OSError):
                await self.disconnect(user_id, websocket)

    def online_user_ids(self) -> set[int]:
        return set(self._connections)


connection_manager = ConnectionManager()
