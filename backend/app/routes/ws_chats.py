"""
WebSocket endpoint for real-time chat.

Authentication: browsers cannot set an Authorization header on a WebSocket
handshake, so the client sends the JWT as a second subprotocol:

    new WebSocket(url, ["strongape.v1", "auth." + token])

Subprotocol headers are not written to access logs the way query strings are.
The server answers with the "strongape.v1" subprotocol only.
"""
from __future__ import annotations

import json
import logging
import asyncio
import uuid
from collections import defaultdict
import time
from typing import Dict, List

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

try:  # Starlette >= 1.0 raises this when receiving on a socket that already closed
    from starlette.websockets import WebSocketDisconnected
except ImportError:  # pragma: no cover - older Starlette
    class WebSocketDisconnected(Exception):  # type: ignore[no-redef]
        pass
from sqlalchemy.future import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.errors import BadRequestException
from app.core.security import decode_token_payload, token_is_current
from app.models.chat import ChatThreadParticipant
from app.models.user import User
from app.schemas.chat import ChatMessageCreate, ChatMessageOut
from app.services.chat import ChatService
from app.services import presence as presence_store

logger = logging.getLogger(__name__)

ws_router = APIRouter()

WS_SUBPROTOCOL = "strongape.v1"
_AUTH_PREFIX = "auth."
MAX_FRAME_CHARS = 8 * 1024          # client frames are small JSON objects
MAX_MESSAGE_CHARS = 2000            # same limit as ChatMessageCreate.content
MAX_CLIENT_ID_CHARS = 64
MAX_CONNECTIONS_PER_USER = 10
MSG_RATE_LIMIT = 20                 # chat messages ...
MSG_RATE_WINDOW = 10.0              # ... per this many seconds, per connection


# ── Connection Manager ────────────────────────────────────────────────────────

class ConnectionManager:
    """Tracks active WebSocket connections grouped by chat thread_id."""

    def __init__(self) -> None:
        # thread_id -> list of (websocket, user_id)
        self._rooms: Dict[int, List[tuple]] = defaultdict(list)

    def connections_for_user(self, user_id: int) -> int:
        return sum(1 for room in self._rooms.values() for _, uid in room if uid == user_id)

    async def close_room(self, thread_id: int, code: int = status.WS_1008_POLICY_VIOLATION) -> None:
        """Disconnect everyone in a thread (used when the thread is deleted)."""
        for ws, _ in list(self._rooms.get(thread_id, [])):
            try:
                await ws.close(code=code)
            except Exception:
                pass
        self._rooms.pop(thread_id, None)

    async def close_user(self, thread_id: int, user_id: int, code: int = status.WS_1000_NORMAL_CLOSURE) -> None:
        """Disconnect one user's sockets in a thread (they deleted the chat for themselves)."""
        room = self._rooms.get(thread_id, [])
        for ws, uid in list(room):
            if uid != user_id:
                continue
            try:
                await ws.close(code=code)
            except Exception:
                pass
        kept = [(ws, uid) for ws, uid in room if uid != user_id]
        if kept:
            self._rooms[thread_id] = kept
        else:
            self._rooms.pop(thread_id, None)

    async def connect(self, websocket: WebSocket, thread_id: int, user_id: int, connection_id: str) -> None:
        await websocket.accept(subprotocol=WS_SUBPROTOCOL)
        self._rooms[thread_id].append((websocket, user_id))
        success = True
        try:
            await presence_store.mark_online(user_id, thread_id, connection_id)
        except Exception as exc:
            logger.error("Failed to mark user %s online in Redis during connect: %s", user_id, exc)
            success = False
        
        if success:
            await self.broadcast(thread_id, {
                "type": "presence",
                "user_id": user_id,
                "online": True
            })
        logger.info("WS connect  user=%s thread=%s peers=%s", user_id, thread_id, len(self._rooms[thread_id]))

    async def disconnect(self, websocket: WebSocket, thread_id: int, user_id: int, connection_id: str) -> None:
        room = [
            (ws, uid) for ws, uid in self._rooms.get(thread_id, []) if ws is not websocket
        ]
        if room:
            self._rooms[thread_id] = room
        else:
            self._rooms.pop(thread_id, None)
        
        try:
            await presence_store.mark_offline(user_id, thread_id, connection_id)
        except Exception as exc:
            logger.error("Failed to mark user %s offline in Redis during disconnect: %s", user_id, exc)
        
        still_online = False
        try:
            still_online = await presence_store.is_online_in_thread(user_id, thread_id)
        except Exception as exc:
            logger.error("Failed to check online status in Redis during disconnect: %s", exc)
            
        if not still_online:
            await self.broadcast(thread_id, {
                "type": "presence",
                "user_id": user_id,
                "online": False
            })
            
        logger.info("WS disconnect user=%s thread=%s", user_id, thread_id)

    async def broadcast(self, thread_id: int, payload: dict) -> None:
        """Send a JSON payload to every connection in the thread room."""
        dead: list = []
        for ws, uid in list(self._rooms.get(thread_id, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append((ws, uid))
        # Prune any connections that errored
        for ws, uid in dead:
            if thread_id in self._rooms:
                self._rooms[thread_id] = [
                    (w, u) for w, u in self._rooms[thread_id] if w is not ws
                ]




manager = ConnectionManager()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _token_from_subprotocols(websocket: WebSocket) -> str | None:
    header = websocket.headers.get("sec-websocket-protocol", "")
    offered = [p.strip() for p in header.split(",") if p.strip()]
    if WS_SUBPROTOCOL not in offered:
        return None
    for proto in offered:
        if proto.startswith(_AUTH_PREFIX):
            return proto[len(_AUTH_PREFIX):]
    return None


def _origin_allowed(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    if origin is None:
        return True  # non-browser clients send no Origin; they still need a valid token
    return origin.rstrip("/") in settings.cors_origins_list


async def _resolve_active_user_id(token: str) -> int | None:
    payload = decode_token_payload(token)
    if not payload:
        return None
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        return None
    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
        if not user or not user.is_active or not token_is_current(payload, user):
            return None
    return user_id


async def _reject(websocket: WebSocket, code: int = status.WS_1008_POLICY_VIOLATION) -> None:
    await websocket.close(code=code)


# ── WebSocket route ───────────────────────────────────────────────────────────

@ws_router.websocket("/ws/chats/{thread_id}")
async def websocket_chat(
    websocket: WebSocket,
    thread_id: int,
):
    """
    Real-time WebSocket endpoint for a specific chat thread.

    Protocol (client → server):
      { "type": "message", "content": "<text>", "client_id": "<optional, echoed back>" }
      { "type": "ping" }
      { "type": "presence_check", "user_id": <int> }

    Protocol (server → client):
      { "type": "message", "data": { ...ChatMessageOut }, "client_id": "<sender's id, if given>" }
      { "type": "message_deleted", "message_id": <int> }
      { "type": "pong" }
      { "type": "presence", "user_id": <int>, "online": <bool> }
      { "type": "error", "detail": "<reason>", "client_id": "<if the error is about a message>" }
    """
    # 1. Check origin and authenticate (closing before accept rejects the handshake)
    if not _origin_allowed(websocket):
        await _reject(websocket)
        return
    token = _token_from_subprotocols(websocket)
    if not token:
        await _reject(websocket)
        return
    try:
        user_id = await _resolve_active_user_id(token)
    except Exception as exc:
        logger.error("WS auth DB error thread=%s: %s", thread_id, exc)
        await _reject(websocket, code=1011)
        return
    if user_id is None:
        await _reject(websocket)
        return
    if manager.connections_for_user(user_id) >= MAX_CONNECTIONS_PER_USER:
        await _reject(websocket, code=1013)  # Try again later
        return

    # 2. Authorise — user must be a participant of this thread
    try:
        async with AsyncSessionLocal() as db:
            part_res = await db.execute(
                select(ChatThreadParticipant).where(
                    (ChatThreadParticipant.thread_id == thread_id)
                    & (ChatThreadParticipant.user_id == user_id)
                )
            )
            if not part_res.scalars().first():
                await _reject(websocket)
                return
    except Exception as exc:
        logger.error("WS auth DB error user=%s thread=%s: %s", user_id, thread_id, exc)
        await _reject(websocket, code=1011)
        return

    # 3. Accept & register
    connection_id = uuid.uuid4().hex
    await manager.connect(websocket, thread_id, user_id, connection_id)

    # 4. Message loop
    verified_targets: dict[int, tuple[bool, float]] = {}
    
    # Spawn a background task to reliably heartbeat every 20s
    async def heartbeat_loop():
        try:
            while True:
                await asyncio.sleep(20.0)
                try:
                    await presence_store.heartbeat(user_id, thread_id, connection_id)
                except Exception as exc:
                    logger.warning("Heartbeat failed for user %s: %s", user_id, exc)
        except asyncio.CancelledError:
            pass
            
    hb_task = None
    try:
        hb_task = asyncio.create_task(heartbeat_loop())
        sent_times: list[float] = []
        # A database session is opened per operation (not for the socket's whole life),
        # so idle chat windows don't hold pooled connections.
        while True:
            raw = await websocket.receive_text()
            if len(raw) > MAX_FRAME_CHARS:
                await websocket.send_json({"type": "error", "detail": "Message too large"})
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON"})
                continue
            if not isinstance(data, dict):
                await websocket.send_json({"type": "error", "detail": "Invalid message"})
                continue

            msg_type = data.get("type")

            if msg_type == "message":
                content = data.get("content")
                content = content.strip() if isinstance(content, str) else ""
                client_id = data.get("client_id")
                if not isinstance(client_id, str) or len(client_id) > MAX_CLIENT_ID_CHARS:
                    client_id = None

                async def send_error(detail: str) -> None:
                    frame = {"type": "error", "detail": detail}
                    if client_id:
                        frame["client_id"] = client_id
                    await websocket.send_json(frame)

                if not content:
                    await send_error("Message is empty")
                    continue
                if len(content) > MAX_MESSAGE_CHARS:
                    await send_error(f"Message is too long (max {MAX_MESSAGE_CHARS} characters)")
                    continue
                now = time.monotonic()
                sent_times = [t for t in sent_times if now - t < MSG_RATE_WINDOW]
                if len(sent_times) >= MSG_RATE_LIMIT:
                    await send_error("You are sending messages too fast")
                    continue
                sent_times.append(now)
                try:
                    async with AsyncSessionLocal() as db:
                        db_msg = await ChatService.send_message(
                            db=db,
                            thread_id=thread_id,
                            sender_id=user_id,
                            obj_in=ChatMessageCreate(content=content),
                        )
                        out = ChatMessageOut.model_validate(db_msg)
                    payload = {"type": "message", "data": out.model_dump(mode="json")}
                    if client_id:
                        payload["client_id"] = client_id
                    await manager.broadcast(thread_id, payload)
                except BadRequestException as exc:
                    await send_error(exc.message)
                except Exception as exc:
                    logger.error("WS send_message error: %s", type(exc).__name__)
                    await send_error("Failed to send message")

            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})

            elif msg_type == "presence_check":
                raw_target = data.get("user_id")
                if raw_target is None or not isinstance(raw_target, int):
                    await websocket.send_json({"type": "error", "detail": "Invalid user_id"})
                    continue
                target_user_id: int = raw_target
                
                now = time.monotonic()

                # Verify target is a participant of this thread (cache result for 5 minutes to avoid slow Postgres hits)
                cached = verified_targets.get(target_user_id)
                if not cached or now - cached[1] > 300.0:
                    # Bounded cache check: evict expired entries first
                    if len(verified_targets) > 100:
                        verified_targets = {k: v for k, v in verified_targets.items() if now - v[1] <= 300.0}
                    # If still too large, clear it entirely to prevent memory growth under attack
                    if len(verified_targets) > 100:
                        verified_targets.clear()

                    async with AsyncSessionLocal() as db:
                        part = await db.execute(
                            select(ChatThreadParticipant).where(
                                (ChatThreadParticipant.thread_id == thread_id)
                                & (ChatThreadParticipant.user_id == target_user_id)
                            )
                        )
                        is_part = part.scalars().first() is not None
                    verified_targets[target_user_id] = (is_part, now)
                    cached = (is_part, now)
                    
                if not cached[0]:
                    await websocket.send_json({"type": "error", "detail": "Forbidden"})
                    continue
                    
                # Always respond with a fresh Redis check (extremely fast)
                try:
                    online = await presence_store.is_online_in_thread(target_user_id, thread_id)
                except Exception as exc:
                    logger.warning("Presence check failed: %s", exc)
                    online = False
                await websocket.send_json({
                    "type": "presence",
                    "user_id": target_user_id,
                    "online": online,
                })

    except (WebSocketDisconnect, WebSocketDisconnected):
        pass
    except Exception:
        logger.exception("WS handler error user=%s thread=%s", user_id, thread_id)
    finally:
        if hb_task:
            hb_task.cancel()
            try:
                await hb_task
            except asyncio.CancelledError:
                pass
            
        try:
            await manager.disconnect(websocket, thread_id, user_id, connection_id)
        except Exception as exc:
            logger.error("Error during WS cleanup for user %s: %s", user_id, exc)
