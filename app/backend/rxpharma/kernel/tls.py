"""The shop server's own TLS certificate, for phones and other PCs on the shop network.

There is no internet and no certificate authority in a shop, so the server makes its
own certificate the first time phones are allowed in. Devices do not trust it because
of who signed it; they trust it because its SHA-256 fingerprint came to them inside
the pairing QR, scanned off this PC's screen. Anything presenting a different
certificate is refused, whatever address it answers on.

The private key is stored encrypted; its passphrase is sealed with DPAPI, so only this
Windows account on this machine can start the listener with it.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import secrets
import socket
from dataclasses import dataclass

_CERT = "server.crt"
_KEY = "server.key"
_PASS = "server.key.sealed"
_VALID_DAYS = 3650


@dataclass(frozen=True)
class ServerCertificate:
    certfile: str
    keyfile: str
    password: str
    sha256: str           # hex, lowercase: what the pairing QR carries


def fingerprint(cert_pem: bytes) -> str:
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding

    der = x509.load_pem_x509_certificate(cert_pem).public_bytes(Encoding.DER)
    return hashlib.sha256(der).hexdigest()


def _make(directory: str, crypto) -> None:  # noqa: ANN001
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "RxPharma shop server")])
    now = _dt.datetime.now(_dt.timezone.utc)
    host = socket.gethostname() or "rxpharma"
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - _dt.timedelta(days=1))
        .not_valid_after(now + _dt.timedelta(days=_VALID_DAYS))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(host), x509.DNSName(f"{host}.local")]), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    password = secrets.token_urlsafe(32)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, _KEY), "wb") as f:
        f.write(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(password.encode("utf-8")),
        ))
    with open(os.path.join(directory, _PASS), "wb") as f:
        f.write(crypto.protect(password))
    with open(os.path.join(directory, _CERT), "wb") as f:   # written last: its presence means "complete"
        f.write(cert.public_bytes(serialization.Encoding.PEM))


def ensure_certificate(directory: str, crypto=None) -> ServerCertificate:  # noqa: ANN001
    """Load the server certificate, creating it on first use. Stable across restarts:
    a paired phone keeps trusting the same fingerprint."""
    if crypto is None:
        from ..contexts.mailbox.crypto import DpapiCrypto
        crypto = DpapiCrypto(description="rxpharma-tls")
    certfile = os.path.join(directory, _CERT)
    if not os.path.exists(certfile):
        _make(directory, crypto)
    with open(certfile, "rb") as f:
        pem = f.read()
    with open(os.path.join(directory, _PASS), "rb") as f:
        password = crypto.unprotect(f.read())
    return ServerCertificate(certfile=certfile, keyfile=os.path.join(directory, _KEY),
                             password=password, sha256=fingerprint(pem))
