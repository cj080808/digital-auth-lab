import os
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, UserCertificate, utc_now

router = APIRouter(prefix="/api/cert", tags=["certificates"])


class ExportRequest(BaseModel):
    password: SecretStr = Field(min_length=8, max_length=128)


def new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def certificate_builder(subject, issuer, public_key, expires):
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
            .public_key(public_key).serial_number(x509.random_serial_number())
            .not_valid_before(utc_now() - timedelta(minutes=1)).not_valid_after(expires))


def authority():
    directory = Path(os.getenv("CHAT_CA_DIR") or Path(__file__).resolve().parents[2] / ".local-ca")
    path = directory / "authority.pem"
    if not path.exists():
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        key = new_key()
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Simple Root CA")])
        cert = (certificate_builder(name, name, key.public_key(), utc_now() + timedelta(days=3650))
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
                .sign(key, hashes.SHA256()))
        with NamedTemporaryFile(dir=directory, delete=False) as temp:
            temp.write(cert.public_bytes(serialization.Encoding.PEM))
            temp.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
        try:
            # Publish the complete pair only if another request has not already created it.
            os.link(temp.name, path)
        except FileExistsError:
            pass
        finally:
            Path(temp.name).unlink(missing_ok=True)
    data = path.read_bytes()
    return x509.load_pem_x509_certificate(data), serialization.load_pem_private_key(data, password=None)


def certificate_state(user, db):
    record = db.query(UserCertificate).filter_by(user_id=user.id, serial_number=user.certificate_serial_number).first()
    if record is None and db.query(UserCertificate.id).filter_by(user_id=user.id, status="revoked").first():
        return {"certificateStatus": "revoked", "issued": True}
    if record is None:
        return {"certificateStatus": "notConfigured", "issued": False}
    valid = record.status == "valid" and record.not_after.replace(tzinfo=utc_now().tzinfo) > utc_now()
    return {"certificateStatus": "valid" if valid else "expired", "issued": True}


@router.get("/status")
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.schemas import success
    return success(certificate_state(user, db))


@router.get("/download/root")
def root_certificate(user: User = Depends(get_current_user)):
    root, _ = authority()
    return Response(root.public_bytes(serialization.Encoding.PEM), media_type="application/x-pem-file")


@router.post("/download/client")
def issue_client(payload: ExportRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 serial: str = Header(default=None, alias="x-chat-client-serial")):
    if not serial and (user.certificate_serial_number or db.query(UserCertificate.id).filter_by(user_id=user.id).first()):
        raise HTTPException(status_code=403, detail="CERT_REQUIRED_FOR_RENEWAL")
    response = client_bundle(payload.password, user, db)
    db.commit()
    return response


def client_bundle(password: SecretStr, user: User, db: Session):
    root, signer = authority()
    key = new_key()
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, user.username)])
    expires = min(utc_now() + timedelta(days=365), root.not_valid_after_utc)
    cert = (certificate_builder(subject, root.subject, key.public_key(), expires)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root.public_key()), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
            .sign(signer, hashes.SHA256()))
    bundle = pkcs12.serialize_key_and_certificates(user.username.encode(), key, cert, [root],
        serialization.BestAvailableEncryption(password.get_secret_value().encode()))
    serial = format(cert.serial_number, "x")
    db.add(UserCertificate(user_id=user.id, serial_number=serial, subject=subject.rfc4514_string(),
                           issuer=root.subject.rfc4514_string(), not_before=cert.not_valid_before_utc,
                           not_after=cert.not_valid_after_utc, status="valid"))
    previous = user.certificate_serial_number
    changed = db.query(User).filter(User.id == user.id, User.certificate_serial_number == previous).update(
        {User.certificate_serial_number: serial}, synchronize_session=False)
    if changed != 1:
        raise HTTPException(status_code=409, detail="CERT_CHANGED")
    if previous:
        db.query(UserCertificate).filter_by(user_id=user.id, serial_number=previous).update({"status": "replaced"})
    db.expire(user, ["certificate_serial_number"])
    return Response(bundle, media_type="application/x-pkcs12", headers={"Cache-Control": "no-store"})
