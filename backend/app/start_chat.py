"""Start the hotspot chat listener with a server certificate for its current IP."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from datetime import timedelta
from tempfile import TemporaryDirectory

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from app.api.cert import authority, certificate_builder, new_key
from app.models import utc_now


def write_server_identity(path, address, root, signer):
    key = new_key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(address))])
    cert = (certificate_builder(name, root.subject, key.public_key(),
                                min(utc_now() + timedelta(days=30), root.not_valid_after_utc))
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root.public_key()), critical=False)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(address)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(signer, hashes.SHA256()))

    (path / "server.key").write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (path / "server.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (path / "root.pem").write_bytes(root.public_bytes(serialization.Encoding.PEM))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("address", type=ipaddress.IPv4Address, help="Hotspot IPv4 address of this PC")
    parser.add_argument("--enroll-only", action="store_true", help="Start enrollment beside an already running chat listener")
    args = parser.parse_args()
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    node = shutil.which("node")
    if not node:
        parser.error("Node.js is required")
    vite = [node, str(frontend / "node_modules/vite/bin/vite.js")]
    entry = frontend / "public" / "chat-entry.json"
    entry.write_text(json.dumps({"url": f"https://{args.address}:8443/chat"}), encoding="utf-8")
    root, signer = authority()
    (frontend / "public/ca_root.pem").write_bytes(root.public_bytes(serialization.Encoding.PEM))
    subprocess.run([*vite, "build"], cwd=frontend, check=True)
    print("CA SHA-256:", root.fingerprint(hashes.SHA256()).hex(":").upper(), flush=True)
    with TemporaryDirectory(prefix="chat-tls-") as directory:
        path = Path(directory)
        write_server_identity(path, args.address, root, signer)
        processes = []
        modes = ["enroll"] if args.enroll_only else ["enroll", "mtls"]
        try:
            for mode in modes:
                processes.append(subprocess.Popen([*vite, "preview", "--mode", mode, "--host", str(args.address)],
                                 cwd=frontend, env={**os.environ, "CHAT_TLS_DIR": directory}))
            while all(process.poll() is None for process in processes):
                time.sleep(0.5)
            for process in processes:
                if process.poll() not in (None, 0):
                    raise SystemExit(process.returncode)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.terminate()
                process.wait()


if __name__ == "__main__":
    main()
