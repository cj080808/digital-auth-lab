"""Opt-in protocol test. Requires Node, frontend dependencies and an existing dist build."""
import ipaddress
import json
from datetime import timedelta
import os
from contextlib import ExitStack
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import time
import uuid

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.x509.oid import ExtendedKeyUsageOID
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from cryptography.hazmat.primitives.serialization import pkcs12
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from app import manage_certificate
from app.models import utc_now
from app.api.cert import authority, certificate_builder
from app.start_chat import write_server_identity


def start(stack, command, cwd, env, port):
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.DEVNULL)
    def stop():
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)
    stack.callback(stop)
    for _ in range(100):
        if process.poll() is not None:
            pytest.fail(f"Listener exited on port {port}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.2):
                return
        except OSError:
            time.sleep(.1)
    pytest.fail(f"Listener did not start on port {port}")


@pytest.mark.skipif(os.getenv("CHAT_TEST_TLS") != "1", reason="set CHAT_TEST_TLS=1 for real TLS listeners")
def test_pki_chat(tmp_path, monkeypatch):
    backend = Path(__file__).resolve().parents[1]
    frontend = backend.parent / "frontend"
    monkeypatch.setenv("CHAT_CA_DIR", str(tmp_path / "ca"))
    root, signer = authority()
    write_server_identity(tmp_path, ipaddress.ip_address("127.0.0.1"), root, signer)
    with ExitStack() as stack:
        with ExitStack() as reserved:
            sockets = [reserved.enter_context(socket.socket()) for _ in range(3)]
            for sock in sockets:
                sock.bind(("127.0.0.1", 0))
            api, enroll, chat = [sock.getsockname()[1] for sock in sockets]
        env = {**os.environ, "DATABASE_URL": "sqlite:///" + (tmp_path / "test.db").as_posix(),
               "CHAT_TLS_DIR": str(tmp_path), "CHAT_BACKEND_PORT": str(api)}
        start(stack, [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(api)], backend, env, api)
        for mode, port in [("enroll", enroll), ("mtls", chat)]:
            start(stack, [shutil.which("node"), "node_modules/vite/bin/vite.js", "preview", "--mode", mode,
                          "--host", "127.0.0.1", "--port", str(port)], frontend, env, port)

        def http(port, context):
            return stack.enter_context(httpx.Client(base_url=f"https://127.0.0.1:{port}", verify=context, trust_env=False))

        trust = ssl.create_default_context(cafile=str(tmp_path / "root.pem"))
        with pytest.raises(httpx.TransportError):
            http(enroll, ssl.create_default_context()).get("/login")
        with pytest.raises(httpx.TransportError):
            http(chat, trust).get("/login")
        enrollment = http(enroll, trust)
        assert enrollment.get("/login").status_code == 200

        with socket.create_connection(("127.0.0.1", enroll)) as raw:
            with trust.wrap_socket(raw, server_hostname="127.0.0.1") as tls:
                print("Negotiated:", tls.version(), tls.cipher()[0])
        accounts = []
        for username in ["alice", "bob"]:
            account = {"username": username, "password": "Correct123"}
            bundle = enrollment.post("/api/auth/register", json={**account, "exportPassword": "import-pass"})
            assert bundle.status_code == 201
            key, cert, _ = pkcs12.load_key_and_certificates(bundle.content, b"import-pass")
            cert.verify_directly_issued_by(root)
            pem = tmp_path / (username + ".pem")
            pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            identity = ssl.create_default_context(cafile=str(tmp_path / "root.pem"))
            identity.load_cert_chain(pem)
            session = http(chat, identity)
            login = session.post("/api/auth/login", json=account)
            assert login.status_code == 200
            ws = stack.enter_context(connect(f"wss://127.0.0.1:{chat}/ws/chat", ssl=identity, proxy=None,
                additional_headers={"Cookie": "accessToken=" + session.cookies["accessToken"]}))
            accounts.append((session, ws, login.json()["data"]["user"]["id"], account))

        with monkeypatch.context() as isolated:
            isolated.setenv("CHAT_CA_DIR", str(tmp_path / "foreign-ca"))
            foreign_root, foreign_key = authority()
        foreign_cert = (certificate_builder(cert.subject, foreign_root.subject, key.public_key(),
                        utc_now() + timedelta(days=1))
                        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), False)
                        .sign(foreign_key, hashes.SHA256()))
        pem.write_bytes(foreign_cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        foreign = ssl.create_default_context(cafile=str(tmp_path / "root.pem"))
        foreign.load_cert_chain(pem)
        with pytest.raises(httpx.TransportError):
            http(chat, foreign).get("/login")

        alice, sender, alice_id, alice_account = accounts[0]
        _, recipient, bob_id, bob_account = accounts[1]
        assert alice.post("/api/auth/login", json=bob_account).status_code == 403
        alice.post(f"/api/social/request/{bob_id}").raise_for_status()
        accounts[1][0].post(f"/api/social/respond/{alice_id}", json={"accept": True}).raise_for_status()
        sender.send(json.dumps({"type": "privateMessage", "requestId": str(uuid.uuid4()),
                                "payload": {"receiverId": bob_id, "content": "TLS chat test"}}))
        assert json.loads(sender.recv(3))["type"] == "messageAccepted"
        assert json.loads(recipient.recv(3))["payload"]["content"] == "TLS chat test"
        assert accounts[1][0].get(f"/api/messages/private/{alice_id}").json()["data"]["total"] == 1
        enrollment.post("/api/auth/login", json=alice_account).raise_for_status()
        export = {"password": "renewed-pass"}
        assert enrollment.post("/api/cert/download/client", json=export).status_code == 403
        assert alice.post("/api/cert/download/client", json=export).status_code == 200
        with pytest.raises(ConnectionClosed) as closed:
            sender.recv(8)
        assert closed.value.rcvd.code == 4401
        subprocess.run([sys.executable, "-m", "app.manage_certificate", "revoke", "bob"], cwd=backend, env=env, check=True)
        with pytest.raises(ConnectionClosed) as revoked:
            recipient.recv(8)
        assert revoked.value.rcvd.code == 4401
        assert accounts[1][0].get("/api/auth/me").status_code == 403

        recovered = tmp_path / "recovered.p12"
        engine = create_engine(env["DATABASE_URL"])
        stack.callback(engine.dispose)
        monkeypatch.setattr(manage_certificate, "SessionLocal", sessionmaker(bind=engine))
        monkeypatch.setattr(manage_certificate, "getpass", lambda _: "recovery-pass")
        monkeypatch.setattr(sys, "argv", ["manage_certificate", "recover", "bob", "--output", str(recovered)])
        manage_certificate.main()
        key, cert, _ = pkcs12.load_key_and_certificates(recovered.read_bytes(), b"recovery-pass")
        cert.verify_directly_issued_by(root)
        pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        recovered_identity = ssl.create_default_context(cafile=str(tmp_path / "root.pem"))
        recovered_identity.load_cert_chain(pem)
        assert http(chat, recovered_identity).post("/api/auth/login", json=bob_account).status_code == 200
