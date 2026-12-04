"""Local administrator operations after independent verification of the account owner."""
import argparse
from getpass import getpass
from pathlib import Path

from app.api.cert import ExportRequest, client_bundle
from app.database import SessionLocal
from app.models import User, UserCertificate


def revoke(db, user):
    previous = user.certificate_serial_number
    if not previous:
        raise ValueError("No active certificate")
    changed = db.query(User).filter_by(id=user.id, certificate_serial_number=previous).update(
        {"certificate_serial_number": None}, synchronize_session=False)
    if changed != 1:
        raise ValueError("Certificate changed concurrently")
    db.query(UserCertificate).filter_by(user_id=user.id, serial_number=previous).update({"status": "revoked"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["revoke", "recover", "grant-admin", "remove-admin"])
    parser.add_argument("username")
    parser.add_argument("--output", type=Path, help="New .p12 file for recovery")
    args = parser.parse_args()
    with SessionLocal() as db:
        user = db.query(User).filter_by(username=args.username.lower()).one_or_none()
        if user is None:
            parser.error("Unknown account")
        if args.action in {"grant-admin", "remove-admin"}:
            user.role = "cert_admin" if args.action == "grant-admin" else "user"
            db.commit()
        elif args.action == "revoke":
            revoke(db, user)
            db.commit()
        else:
            if not args.output:
                parser.error("Supply --output for the new .p12 file")
            password = ExportRequest(password=getpass("New export password (8-128 characters): ")).password
            if password.get_secret_value() != getpass("Repeat export password: "):
                parser.error("Passwords differ")
            bundle = client_bundle(password, user, db)
            with args.output.open("xb") as file:
                file.write(bundle.body)
            db.commit()
        print("Completed:", args.action, args.username)


if __name__ == "__main__":
    main()
