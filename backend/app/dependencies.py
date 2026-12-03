from typing import Optional

import jwt
from fastapi import Cookie, Header, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserCertificate
from app.security import COOKIE_NAME, decode_access_token


def certificate_matches(user: User, serial: Optional[str]) -> bool:
    # Only the loopback backend accepts the identity forwarded by the TLS listener.
    return serial is None or serial.lstrip("0").lower() == user.certificate_serial_number


def require_matching_certificate(user: User, serial: Optional[str], db: Session) -> None:
    if certificate_matches(user, serial):
        return
    presented = db.query(UserCertificate).filter_by(serial_number=serial.lstrip("0").lower()).first()
    if presented is None:
        reason = "CERT_UNKNOWN"
    elif presented.user_id == user.id and presented.status == "revoked":
        reason = "CERT_REVOKED"
    elif presented.user_id == user.id:
        reason = "CERT_REPLACED"
    else:
        reason = "CERT_OTHER_ACCOUNT"
    raise HTTPException(status_code=403, detail=reason)


def get_current_user(
    serial: Optional[str] = Header(default=None, alias="x-chat-client-serial"),
    access_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    if not access_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="UNAUTHORIZED")
    try:
        user_id = decode_access_token(access_token)
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="UNAUTHORIZED") from None
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="UNAUTHORIZED")
    require_matching_certificate(user, serial, db)
    return user
