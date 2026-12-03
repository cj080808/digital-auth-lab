from cryptography import x509
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def test_issue_certificate_for_current_user(client, monkeypatch, tmp_path):
    monkeypatch.setenv("CHAT_CA_DIR", str(tmp_path))
    url = "/api/cert/download/client"
    body = {"password": "certificate-pass"}
    assert client.post(url, json=body).status_code == 401
    account = {"username": "alice", "password": "Correct123"}
    client.post("/api/auth/register", json=account)
    client.post("/api/auth/login", json=account)
    assert client.get("/api/cert/status").json()["data"]["issued"] is False
    root = x509.load_pem_x509_certificate(client.get("/api/cert/download/root").content)
    response = client.post(url, json=body)
    assert response.status_code == 200
    key, cert, chain = pkcs12.load_key_and_certificates(response.content, b"certificate-pass")
    assert chain == [root]
    cert.verify_directly_issued_by(root)
    assert cert.public_key() == key.public_key()
    assert cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == "alice"
    assert ExtendedKeyUsageOID.CLIENT_AUTH in cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert client.get("/api/auth/me").json()["data"]["certificateStatus"] == "valid"
    assert client.get("/api/cert/status").json()["data"]["issued"] is True

    client.base_url = "https://testserver"
    identity = {"x-chat-client-serial": format(cert.serial_number, "x")}
    wrong = {"x-chat-client-serial": "deadbeef"}
    assert client.post("/api/auth/login", json=account, headers=wrong).status_code == 403
    assert client.post("/api/auth/login", json=account, headers=identity).status_code == 200
    assert client.get("/api/auth/me", headers=wrong).status_code == 403
    assert client.get("/api/auth/me", headers=identity).status_code == 200
    assert client.post(url, json=body).json()["error"]["code"] == "CERT_REQUIRED_FOR_RENEWAL"
    with client.websocket_connect("wss://testserver/ws/chat", headers=identity) as socket:
        assert client.post(url, json=body, headers=identity).status_code == 200
        socket.send_text("{}")
        assert socket.receive() == {"type": "websocket.close", "code": 4401, "reason": ""}
    replaced = client.post("/api/auth/login", json=account, headers=identity)
    assert replaced.json()["error"]["code"] == "CERT_REPLACED"
    other = {"username": "bob", "password": "Correct123"}
    client.post("/api/auth/register", json=other)
    mismatch = client.post("/api/auth/login", json=other, headers=identity)
    assert mismatch.json()["error"]["code"] == "CERT_OTHER_ACCOUNT"


def test_registration_issues_first_login_certificate(client, monkeypatch, tmp_path):
    monkeypatch.setenv("CHAT_CA_DIR", str(tmp_path))
    account = {"username": "alice", "password": "Correct123"}
    enrollment = dict(account, exportPassword="import-pass")
    response = client.post("/api/auth/register", json=enrollment)
    assert response.status_code == 201
    _, cert, _ = pkcs12.load_key_and_certificates(response.content, b"import-pass")
    identity = {"x-chat-client-serial": format(cert.serial_number, "x")}
    assert client.post("/api/auth/register", json=enrollment).status_code == 409
    assert client.post("/api/auth/login", json=account, headers=identity).status_code == 200
