import asyncio
import json
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.dependencies import certificate_matches
from app.api.social import friends
from app.database import get_db
from app.models import Message, User, UserCertificate, utc_now
from app.security import COOKIE_NAME, decode_access_token
from app.websocket.connections import connection_manager


router = APIRouter()
MAX_MESSAGE_LENGTH = 2000


def wire_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def error_message(request_id: Optional[str], code: str, message: str) -> dict:
    return {
        "type": "error",
        "requestId": request_id,
        "payload": {"code": code, "message": message},
    }


@router.websocket("/ws/chat")
async def chat_socket(websocket: WebSocket, db: Session = Depends(get_db)):
    token = websocket.cookies.get(COOKIE_NAME)
    if not token:
        await websocket.close(code=4401)
        return
    try:
        user_id = decode_access_token(token)
    except (jwt.InvalidTokenError, ValueError):
        await websocket.close(code=4401)
        return

    serial = websocket.headers.get("x-chat-client-serial")
    bind = db.get_bind()

    def authorized():
        try:
            decode_access_token(token)
        except (jwt.InvalidTokenError, ValueError):
            return False
        with Session(bind) as current:
            user = current.get(User, user_id)
            if user is None or not certificate_matches(user, serial):
                return False
            if serial is None:
                return user.certificate_serial_number is None and not current.query(UserCertificate.id).filter_by(user_id=user_id).first()
            cert = current.query(UserCertificate).filter_by(user_id=user_id, serial_number=user.certificate_serial_number).first()
            return bool(cert and cert.status == "valid" and cert.not_after.replace(tzinfo=timezone.utc) > utc_now())

    if not authorized():
        await websocket.close(code=4401)
        return
    await connection_manager.connect(user_id, websocket, authorized)
    try:
        while authorized():
            try:
                raw = await asyncio.wait_for(websocket.receive_text(), timeout=5)
            except asyncio.TimeoutError:
                continue
            if not authorized():
                break
            request_id = None
            try:
                event = json.loads(raw)
                request_id_value = event.get("requestId")
                if isinstance(request_id_value, str):
                    request_id = str(UUID(request_id_value))
                if event.get("type") != "privateMessage":
                    raise ValueError("UNSUPPORTED_MESSAGE")
                payload = event.get("payload")
                if not isinstance(payload, dict):
                    raise ValueError("INVALID_MESSAGE")
                receiver_id = payload.get("receiverId")
                content = payload.get("content")
                if not isinstance(receiver_id, int) or isinstance(receiver_id, bool):
                    raise ValueError("INVALID_MESSAGE")
                if not isinstance(content, str) or not content.strip() or len(content) > MAX_MESSAGE_LENGTH:
                    raise ValueError("INVALID_MESSAGE")
            except (json.JSONDecodeError, AttributeError, TypeError, ValueError):
                await websocket.send_json(error_message(request_id, "VALIDATION_ERROR", "消息格式无效"))
                continue

            sender = db.get(User, user_id)
            receiver = db.get(User, receiver_id)
            if sender is None:
                await websocket.send_json(error_message(request_id, "UNAUTHORIZED", "登录已失效，请重新登录"))
                await websocket.close(code=4401)
                return
            if receiver is None:
                await websocket.send_json(error_message(request_id, "NOT_FOUND", "接收用户不存在"))
                continue
            if not friends(db, sender.id, receiver.id):
                await websocket.send_json(error_message(request_id, "FORBIDDEN", "双方成为好友后才能私聊"))
                continue
            message = Message(
                sender_id=sender.id,
                receiver_id=receiver.id,
                content=content.strip(),
                created_at=utc_now(),
            )
            db.add(message)
            db.commit()
            db.refresh(message)
            created_at = wire_datetime(message.created_at)
            message_id = message.id
            sender_id = sender.id
            sender_name = sender.display_name

            await websocket.send_json(
                {
                    "type": "messageAccepted",
                    "requestId": request_id,
                    "payload": {"messageId": message_id, "createdAt": created_at},
                }
            )
            await connection_manager.send_user(
                receiver_id,
                {
                    "type": "messageReceived",
                    "requestId": request_id,
                    "payload": {
                        "id": message_id,
                        "senderId": sender_id,
                        "senderName": sender_name,
                        "receiverId": receiver_id,
                        "content": content.strip(),
                        "createdAt": created_at,
                        "signatureStatus": "unverified",
                    },
                },
            )
        await websocket.close(code=4401)
    except WebSocketDisconnect:
        pass
    finally:
        await connection_manager.disconnect(user_id, websocket)
