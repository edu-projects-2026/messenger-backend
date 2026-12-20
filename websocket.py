import asyncio
from contextlib import suppress
from time import time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from auth import decode_token
from database import SessionFactory
from messaging import save_message
from models import User
from schemas import MessageRead, WebSocketMessage

router = APIRouter()


class ConnectionManager:
    def __init__(self) -> None:
        self.connections: dict[int, dict[WebSocket, asyncio.Lock]] = {}

    async def connect(self, user_id: int, socket: WebSocket) -> None:
        await socket.accept()
        self.connections.setdefault(user_id, {})[socket] = asyncio.Lock()

    def disconnect(self, user_id: int, socket: WebSocket) -> None:
        sockets = self.connections.get(user_id)
        if sockets is not None:
            sockets.pop(socket, None)
            if not sockets:
                self.connections.pop(user_id, None)

    async def send(self, user_id: int, socket: WebSocket, payload: dict) -> None:
        lock = self.connections.get(user_id, {}).get(socket)
        if lock is None:
            return
        async with lock:
            if socket not in self.connections.get(user_id, {}):
                return
            try:
                async with asyncio.timeout(5):
                    await socket.send_json(payload)
            except (TimeoutError, WebSocketDisconnect, OSError, RuntimeError):
                self.disconnect(user_id, socket)
                with suppress(TimeoutError, WebSocketDisconnect, OSError, RuntimeError):
                    async with asyncio.timeout(1):
                        await socket.close(code=1011)

    async def broadcast(self, user_ids: list[int], message: MessageRead) -> None:
        payload = {"event": "message", **message.model_dump(mode="json")}
        await asyncio.gather(
            *(
                self.send(user_id, socket, payload)
                for user_id in user_ids
                for socket in self.connections.get(user_id, {})
            )
        )


manager = ConnectionManager()


@router.websocket("/ws")
async def websocket_endpoint(socket: WebSocket):
    try:
        user_id, expires_at = decode_token(socket.query_params.get("token", ""))
    except HTTPException:
        await socket.close(code=1008)
        return

    async with SessionFactory() as session:
        exists = await session.get(User, user_id) is not None
    if not exists:
        await socket.close(code=1008)
        return

    await manager.connect(user_id, socket)
    try:
        while True:
            try:
                async with asyncio.timeout(expires_at - time()):
                    frame = await socket.receive()
            except TimeoutError:
                manager.disconnect(user_id, socket)
                await socket.close(code=1008, reason="Token expired")
                return
            if frame["type"] == "websocket.disconnect":
                return

            try:
                data = WebSocketMessage.model_validate_json(frame.get("text") or "")
                async with SessionFactory() as session:
                    message, recipients = await save_message(session, data.chat_id, user_id, data)
            except ValidationError:
                await manager.send(
                    user_id, socket, {"event": "error", "status": 422, "detail": "Invalid message"}
                )
            except HTTPException as exc:
                await manager.send(
                    user_id, socket, {"event": "error", "status": exc.status_code, "detail": exc.detail}
                )
            else:
                await manager.broadcast(recipients, message)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(user_id, socket)
