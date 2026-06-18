"""
gen_cert.py — Generate a self-signed TLS certificate for development.
Run once:  python gen_cert.py
Produces:  cert.pem  (certificate)
           key.pem   (private key)

For production use a real certificate from Let's Encrypt or your CA.
"""

import datetime
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import ipaddress
import os

CERT_FILE = os.path.join(os.path.dirname(__file__), "cert.pem")
KEY_FILE  = os.path.join(os.path.dirname(__file__), "key.pem")

def generate():
    # Generate RSA 2048 private key
    key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME,             "PK"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME,   "Sindh"),
        x509.NameAttribute(NameOID.LOCALITY_NAME,            "Karachi"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME,        "SSUET"),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Digital Library"),
        x509.NameAttribute(NameOID.COMMON_NAME,              "localhost"),
    ])

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
        .not_valid_after(
            datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(days=365)
        )
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
            ]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    with open(KEY_FILE, "wb") as f:
        f.write(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ))

    with open(CERT_FILE, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))

    print(f"Certificate : {CERT_FILE}")
    print(f"Private key : {KEY_FILE}")
    print("Valid for   : 365 days")
    print("\nDone. Run app.py to start the HTTPS server.")

if __name__ == "__main__":
    generate()
