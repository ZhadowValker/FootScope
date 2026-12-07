"""This computer's network addresses and the security certificate the phones connect with.

Phones need HTTPS before a web page may use their camera.  We make our own
certificate (self-signed) that lists every address of this PC.  The first time,
each phone shows a warning that the user accepts once.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import socket
from pathlib import Path


def lan_addresses() -> list[str]:
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))           # no packet is sent; picks the main network card
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    good = [ip for ip in ips if not ip.startswith("127.") and not ip.startswith("169.254.")]
    return sorted(good, key=lambda ip: (not ip.startswith("192.168."), ip))


def ensure_certificate(folder: Path) -> tuple[Path, Path, bool]:
    """Create (or renew) cert.pem/key.pem covering all current addresses. Returns (cert, key, renewed)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    folder.mkdir(parents=True, exist_ok=True)
    cert_p, key_p = folder / "cert.pem", folder / "key.pem"
    host = socket.gethostname()
    ips = lan_addresses() + ["127.0.0.1"]
    names = sorted({host, f"{host}.local", "localhost"})
    if cert_p.exists() and key_p.exists():
        try:
            cert = x509.load_pem_x509_certificate(cert_p.read_bytes())
            san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            have = {str(i) for i in san.get_values_for_type(x509.IPAddress)}
            fresh = cert.not_valid_after_utc > dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30)
            if set(ips) <= have and fresh:
                return cert_p, key_p, False
        except Exception:
            pass
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"FootScope Lab on {host}"),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "FootScope Lab (this computer only)")])
    now = dt.datetime.now(dt.timezone.utc)
    san = [x509.DNSName(n) for n in names] + [x509.IPAddress(ipaddress.ip_address(ip)) for ip in ips]
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=800))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    key_p.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
    cert_p.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_p, key_p, True
