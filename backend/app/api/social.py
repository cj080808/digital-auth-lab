from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Friendship, PlazaPost, User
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
    return success({**summary(peer), "state": relationship_state(link, user.id)})


def relationship_state(link, uid):
    if not link:
        return "none"
    if link.accepted:
        return "friend"
    return "sent" if link.requester_id == uid else "incoming"


class PostText(BaseModel):
    content: str = Field(min_length=1, max_length=500, pattern=r"\S")


@router.post("/posts", status_code=201)
def publish(body: PostText, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    post = PlazaPost(author_id=user.id, content=body.content.strip())
    db.add(post)
    db.commit()
    return success({"id": post.id})


@router.get("/posts")
def posts(before: int = Query(default=0, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(PlazaPost, User, Friendship).join(User, PlazaPost.author_id == User.id).outerjoin(
        Friendship, or_(and_(Friendship.low_id == user.id, Friendship.high_id == User.id),
                        and_(Friendship.high_id == user.id, Friendship.low_id == User.id)))
    if before:
        rows = rows.filter(PlazaPost.id < before)
    page = rows.order_by(PlazaPost.id.desc()).limit(21).all()
    return success({"items": [{"id": post.id, "content": post.content, "author": summary(author),
                               "createdAt": post.created_at.replace(tzinfo=timezone.utc).isoformat(),
                               "state": "self" if author.id == user.id else relationship_state(link, user.id)}
                              for post, author, link in page[:20]], "more": len(page) > 20})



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
