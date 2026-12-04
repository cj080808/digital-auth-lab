from cryptography.hazmat.primitives.serialization import pkcs12

from app.database import get_db
from app.main import app
from app.models import User


def test_recovery_requires_independent_approval_and_code(client, tmp_path, monkeypatch):
    monkeypatch.setenv("CHAT_CA_DIR", str(tmp_path))
    client.base_url = "https://testserver"
    credentials = {}
    identities = {}
    for name in ["alice", "officer"]:
        credentials[name] = {"username": name, "password": "Correct123"}
        registered = client.post("/api/auth/register", json={**credentials[name], "exportPassword": "test-pass"})
        _, cert, _ = pkcs12.load_key_and_certificates(registered.content, b"test-pass")
        identities[name] = {"x-chat-client-serial": format(cert.serial_number, "x")}
    client.post("/api/auth/login", json=credentials["alice"])
    reason = {"reason": "lost device"}
    ticket = client.post("/api/recovery/apply", json=reason).json()["data"]["id"]
    assert client.post("/api/recovery/apply", json=reason).json()["data"]["id"] == ticket
    decision = {"reason": "verified in person", "approve": True}
    endpoint = f"/api/recovery/review/{ticket}"
    assert client.post(endpoint, json=decision, headers=identities["alice"]).status_code == 403
    provider = app.dependency_overrides[get_db]()
    db = next(provider)
    db.query(User).filter_by(username="officer").update({"role": "cert_admin"})
    db.commit()
    provider.close()
    client.post("/api/auth/login", json=credentials["officer"])
    assert client.post(endpoint, json=decision).status_code == 403
    officer = identities["officer"]
    self_ticket = client.post("/api/recovery/apply", json=reason).json()["data"]["id"]
    assert client.post(f"/api/recovery/review/{self_ticket}", json=decision, headers=officer).status_code == 403
    code = client.post(endpoint, json=decision, headers=officer).json()["data"]["code"]
    assert client.post(endpoint, json=decision, headers=officer).status_code == 409
    assert client.post("/api/auth/login", json=credentials["alice"], headers=identities["alice"]).status_code == 403
    client.post("/api/auth/login", json=credentials["alice"])
    assert "code" not in client.get("/api/recovery/mine").json()["data"]
    claim = f"/api/recovery/claim/{ticket}"
    assert client.post(claim, json={"password":"test-pass", "code":"wrong"}).status_code == 403
    payload = {"password":"test-pass", "code":code}
    first = client.post(claim, json=payload)
    assert first.status_code == 200
    assert client.post(claim, json=payload).content == first.content
    _, cert, _ = pkcs12.load_key_and_certificates(first.content, b"test-pass")
    assert client.post("/api/auth/login", json=credentials["alice"], headers={"x-chat-client-serial":format(cert.serial_number,"x")}).status_code == 200
