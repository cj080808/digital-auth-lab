from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Friendship, User
from app.schemas import success

router = APIRouter(prefix="/api/social")


def pair(a, b):
    return tuple(sorted((a, b)))


def friends(db, a, b):
    link = db.get(Friendship, pair(a, b))
    return bool(link and link.accepted)


def related_users(db, uid):
    return db.query(User, Friendship).join(Friendship, or_(
        and_(Friendship.low_id == uid, Friendship.high_id == User.id),
        and_(Friendship.high_id == uid, Friendship.low_id == User.id)))


def summary(user):
    return {"id": user.id, "username": user.username, "displayName": user.display_name}


@router.get("/requests")
def requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = related_users(db, user.id).filter(Friendship.accepted.is_(False)).order_by(User.username)
    return success([{**summary(peer), "incoming": link.requester_id != user.id} for peer, link in rows])


@router.get("/search")
def search(username: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    peer = db.query(User).filter_by(username=username.strip().lower()).first()
    if peer is None or peer.id == user.id:
        return success(None)
    link = db.get(Friendship, pair(peer.id, user.id))
    state = "none"
    if link:
        state = "friend" if link.accepted else ("sent" if link.requester_id == user.id else "incoming")
    return success({**summary(peer), "state": state})


@router.post("/request/{peer_id}")
def send_request(peer_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if peer_id == user.id or db.get(User, peer_id) is None:
        raise HTTPException(404, "NOT_FOUND")
    low, high = pair(peer_id, user.id)
    if db.get(Friendship, (low, high)) is None:
        db.add(Friendship(low_id=low, high_id=high, requester_id=user.id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(Friendship, (low, high)) is None:
                raise
    return success({})


class Decision(BaseModel):
    accept: bool


@router.post("/respond/{peer_id}")
def respond(peer_id: int, decision: Decision, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    low, high = pair(peer_id, user.id)
    pending = db.query(Friendship).filter_by(low_id=low, high_id=high, requester_id=peer_id, accepted=False)
    changed = pending.update({"accepted": True}) if decision.accept else pending.delete()
    if not changed:
        raise HTTPException(404, "NOT_FOUND")
    db.commit()
    return success({})


class ProfileEdit(BaseModel):
    nickname: str = Field(min_length=1, max_length=80, pattern=r"\S")


@router.post("/profile")
def update_profile(edit: ProfileEdit, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.display_name = edit.nickname.strip()
    db.commit()
    return success(summary(user))
