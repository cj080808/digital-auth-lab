import hashlib
import secrets
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.cert import ExportRequest, certificate_state, client_bundle
from app.database import get_db
from app.dependencies import get_current_user
from app.manage_certificate import revoke
from app.models import Recovery, User, UserCertificate, utc_now
from app.schemas import success
from fastapi import Response

router = APIRouter(prefix="/api/recovery")
WINDOW = timedelta(minutes=10)


class Reason(BaseModel):
    reason: str = Field(min_length=1, max_length=256, pattern=r"\S")


class Decision(Reason):
    approve: bool


class Claim(ExportRequest):
    code: str = Field(min_length=1, max_length=128)


def admin(user: User = Depends(get_current_user), db: Session = Depends(get_db),
          serial: str = Header(default=None, alias="x-chat-client-serial")):
    if not serial or user.role != "cert_admin" or certificate_state(user, db)["certificateStatus"] != "valid":
        raise HTTPException(403, "FORBIDDEN")
    return user


def cleanup(db):
    cutoff = utc_now() - WINDOW
    db.query(Recovery).filter(Recovery.state == "approved", Recovery.reviewed_at < cutoff).update(
        {"state": "expired", "active_user": None, "code_hash": None}, synchronize_session=False)
    db.query(Recovery).filter(Recovery.bundle.is_not(None), Recovery.claimed_at < cutoff).update(
        {"bundle": None, "code_hash": None}, synchronize_session=False)
    db.commit()


def details(r):
    if not r:
        return None
    return {"id": r.id, "state": r.state, "reason": r.reason, "note": r.note,
            "reviewer": r.reviewer, "createdAt": r.created_at, "reviewedAt": r.reviewed_at,
            "claimedAt": r.claimed_at, "retry": r.bundle is not None}


@router.get("/mine")
def mine(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cleanup(db)
    return success(details(db.query(Recovery).filter_by(user_id=user.id).order_by(Recovery.id.desc()).first()))


@router.post("/apply")
def apply(body: Reason, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cleanup(db)
    if not db.query(UserCertificate.id).filter_by(user_id=user.id).first():
        raise HTTPException(400, "FIRST_ENROLLMENT")
    row = db.query(Recovery).filter_by(active_user=user.id).first()
    if not row:
        row = Recovery(user_id=user.id, active_user=user.id, original_serial=user.certificate_serial_number, reason=body.reason.strip())
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            row = db.query(Recovery).filter_by(active_user=user.id).one()
    return success(details(row))


@router.get("/queue")
def queue(page: int = 1, reviewer: User = Depends(admin), db: Session = Depends(get_db)):
    cleanup(db)
    rows = db.query(Recovery, User.username).join(User, User.id == Recovery.user_id).order_by(
        (Recovery.state == "pending").desc(), Recovery.id.desc()).offset(max(page-1, 0)*50).limit(50)
    return success([{**details(r), "username": name} for r, name in rows])


@router.post("/review/{rid}")
def review(rid: int, body: Decision, reviewer: User = Depends(admin), db: Session = Depends(get_db)):
    row = db.get(Recovery, rid)
    if not row or row.user_id == reviewer.id:
        raise HTTPException(403, "FORBIDDEN")
    code = secrets.token_urlsafe(18) if body.approve else None
    values = {"state": "approved" if code else "rejected", "reviewer": reviewer.id, "note": body.reason.strip(),
              "reviewed_at": utc_now(), "code_hash": digest(code) if code else None}
    if not code:
        values["active_user"] = None
    if not db.query(Recovery).filter_by(id=rid, state="pending").update(values):
        raise HTTPException(409, "CERT_CHANGED")
    owner = db.get(User, row.user_id)
    if code and owner.certificate_serial_number != row.original_serial:
        raise HTTPException(409, "CERT_CHANGED")
    if code and owner.certificate_serial_number:
        revoke(db, owner)
    db.commit()
    return success({"code": code})


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


@router.post("/claim/{rid}")
def claim(rid: int, body: Claim, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cleanup(db)
    row = db.get(Recovery, rid)
    if not row or row.user_id != user.id or not row.code_hash or not secrets.compare_digest(row.code_hash, digest(body.code)):
        raise HTTPException(403, "FORBIDDEN")
    if row.state == "claimed" and row.issued_serial == user.certificate_serial_number and row.bundle:
        return Response(row.bundle, media_type="application/x-pkcs12", headers={"Cache-Control":"no-store"})
    if user.certificate_serial_number or not db.query(Recovery).filter_by(id=rid, state="approved").update(
            {"state":"claimed", "claimed_at":utc_now(), "active_user":None}):
        raise HTTPException(409, "CERT_CHANGED")
    response = client_bundle(body.password, user, db)
    row.bundle = response.body
    row.issued_serial = user.certificate_serial_number
    db.commit()
    return response

@router.get("/users")
def directory(page: int = 1, username: str = "", reviewer: User = Depends(admin), db: Session = Depends(get_db)):
    rows = db.query(User).filter(User.username.startswith(username.strip().lower(), autoescape=True)).order_by(User.username)
    return success([{"username": u.username, "role": u.role, **certificate_state(u, db)}
                    for u in rows.offset(max(page-1, 0)*50).limit(50)])
