from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path


def new_udp_key() -> str:
    return secrets.token_bytes(32).hex()


def udp_mac(key_hex: str, packet: bytes) -> bytes:
    key = bytes.fromhex(key_hex)
    return hmac.new(key, packet, hashlib.sha256).digest()[:4]


def verify_udp_mac(key_hex: str, packet: bytes, mac: bytes) -> bool:
    if len(mac) != 4:
        return False
    return hmac.compare_digest(udp_mac(key_hex, packet), mac)


def sha256_fingerprint(pem: bytes) -> str:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    certificate = x509.load_pem_x509_certificate(pem)
    return certificate.fingerprint(hashes.SHA256()).hex().upper()


def generate_self_signed_certificate(
    directory: Path, common_name: str = "PadRemote"
) -> tuple[Path, Path, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    import datetime

    directory.mkdir(parents=True, exist_ok=True)
    key_path = directory / "padremote.key"
    cert_path = directory / "padremote.crt"
    if key_path.exists() != cert_path.exists():
        raise RuntimeError("The PadRemote TLS certificate and private key are incomplete.")
    if key_path.exists():
        cert_pem = cert_path.read_bytes()
        return key_path, cert_path, sha256_fingerprint(cert_pem)

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=3650))
        .sign(key, hashes.SHA256())
    )
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_temp = key_path.with_suffix(".key.tmp")
    cert_temp = cert_path.with_suffix(".crt.tmp")
    try:
        key_temp.write_bytes(key_pem)
        cert_temp.write_bytes(cert_pem)
        key_temp.replace(key_path)
        cert_temp.replace(cert_path)
    finally:
        key_temp.unlink(missing_ok=True)
        cert_temp.unlink(missing_ok=True)
    return key_path, cert_path, sha256_fingerprint(cert_pem)
