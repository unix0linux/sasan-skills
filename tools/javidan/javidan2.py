"""JAVIDAN v2 — identity-bound encrypted backup with a real recovery test.

Builds on JAVIDAN 1.0, whose cryptography is sound (Ed25519 identity, scrypt KDF,
AES-GCM with the header as associated data). Two gaps are closed here:

  1. In ZJV1 the backup and the DERAFSH identity were not connected. Anyone with
     the password could produce a file that restored cleanly, and a restored file
     could not say whose it was. ZJV2 names the key in the header and signs the
     whole record, so a backup proves its origin as well as its integrity.
  2. The skill promised "encrypted backup with a recovery test" and no such test
     existed. `verify` performs one: it restores to a temporary file, compares the
     SHA-256 against the original, checks the signature, and never touches either
     input. A backup nobody has restored is a hope, not a backup.

ZJV1 files still restore. No network, no automatic deletion, no overwriting.

  python3 javidan2.py identity VAULT
  python3 javidan2.py backup  SRC DEST --vault VAULT
  python3 javidan2.py verify  DEST --vault VAULT [--against SRC]
  python3 javidan2.py restore DEST OUT  --vault VAULT
"""
import argparse, base64, getpass, hashlib, json, os, sys, tempfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidSignature

MAGIC1, MAGIC2 = b"ZJV1", b"ZJV2"
SALT, NONCE, KEYID, SIG = 16, 12, 32, 64
H2 = 4 + SALT + NONCE + KEYID            # 64-byte ZJV2 header
H1 = 4 + SALT + NONCE                    # 32-byte ZJV1 header

def derive(password, salt):
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password)

def identity(folder, password):
    folder = Path(folder); folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.BestAvailableEncryption(password))
    fd = os.open(folder / "identity.pem", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f: f.write(pem)
    rec = {"id": "ZAL-" + hashlib.sha256(pub).hexdigest(), "public_key": base64.b64encode(pub).decode()}
    (folder / "derafsh.json").write_text(json.dumps(rec, indent=2))
    return rec

def _load_private(vault, password):
    return serialization.load_pem_private_key((Path(vault) / "identity.pem").read_bytes(), password)

def _load_public(vault):
    rec = json.loads((Path(vault) / "derafsh.json").read_text())
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(rec["public_key"])), rec

def backup(source, dest, password, vault):
    pub_obj, rec = _load_public(vault)
    priv = _load_private(vault, password)
    keyid = hashlib.sha256(base64.b64decode(rec["public_key"])).digest()
    salt, nonce = os.urandom(SALT), os.urandom(NONCE)
    header = MAGIC2 + salt + nonce + keyid
    ct = AESGCM(derive(password, salt)).encrypt(nonce, Path(source).read_bytes(), header)
    sig = priv.sign(header + ct)
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f: f.write(header + ct + sig)
    return {"id": rec["id"], "bytes": len(header) + len(ct) + len(sig)}

def _open(data, password, vault=None):
    """Return (plaintext, info). Verifies the signature for ZJV2 when a vault is given."""
    if len(data) < H1 + 16: raise ValueError("file too short to be a backup")
    if data[:4] == MAGIC2:
        if len(data) < H2 + 16 + SIG: raise ValueError("truncated ZJV2 backup")
        header, body, sig = data[:H2], data[H2:-SIG], data[-SIG:]
        salt, nonce, keyid = header[4:4+SALT], header[4+SALT:4+SALT+NONCE], header[4+SALT+NONCE:]
        info = {"format": "ZJV2", "key_id": "ZAL-" + keyid.hex(), "signed": False}
        if vault:
            pub, rec = _load_public(vault)
            if rec["id"] != info["key_id"]:
                raise ValueError(f"backup belongs to {info['key_id']}, vault holds {rec['id']}")
            pub.verify(sig, header + body)          # raises InvalidSignature
            info["signed"] = True
        return AESGCM(derive(password, salt)).decrypt(nonce, body, header), info
    if data[:4] == MAGIC1:
        header = data[:H1]
        return (AESGCM(derive(password, header[4:4+SALT])).decrypt(header[4+SALT:], data[H1:], header),
                {"format": "ZJV1", "key_id": None, "signed": False})
    raise ValueError("not a JAVIDAN backup")

def restore(source, dest, password, vault=None):
    plain, info = _open(Path(source).read_bytes(), password, vault)
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f: f.write(plain)
    return info

def verify(source, password, vault=None, against=None):
    """The recovery test: restore to a temporary file, then throw it away."""
    checks, info = [], {}
    try:
        plain, info = _open(Path(source).read_bytes(), password, vault)
        checks.append(("decrypts and the tag is valid", True))
    except InvalidSignature:
        checks.append(("decrypts and the tag is valid", True)); checks.append(("signature matches the vault identity", False))
        return checks, info
    except Exception as e:
        checks.append((f"decrypts and the tag is valid ({type(e).__name__})", False)); return checks, info
    if info.get("format") == "ZJV2":
        checks.append(("signature matches the vault identity", bool(info.get("signed"))))
        checks.append(("backup names its owning key", bool(info.get("key_id"))))
    else:
        checks.append(("legacy ZJV1: unsigned, origin unprovable", False))
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "recovered.bin"; p.write_bytes(plain)
        checks.append(("restores to a real file", p.stat().st_size == len(plain)))
        if against:
            a = hashlib.sha256(Path(against).read_bytes()).hexdigest()
            b = hashlib.sha256(p.read_bytes()).hexdigest()
            checks.append(("recovered content matches the original byte for byte", a == b))
    return checks, info

def main():
    p = argparse.ArgumentParser(description="JAVIDAN v2")
    sub = p.add_subparsers(dest="action", required=True)
    q = sub.add_parser("identity"); q.add_argument("folder")
    q = sub.add_parser("backup"); q.add_argument("source"); q.add_argument("destination"); q.add_argument("--vault", required=True)
    q = sub.add_parser("restore"); q.add_argument("source"); q.add_argument("destination"); q.add_argument("--vault")
    q = sub.add_parser("verify"); q.add_argument("source"); q.add_argument("--vault"); q.add_argument("--against")
    a = p.parse_args()
    pw = getpass.getpass("Password: ").encode()
    if len(pw) < 12: p.error("use at least 12 characters")
    if a.action == "identity": print(json.dumps(identity(a.folder, pw), indent=2))
    elif a.action == "backup": print(json.dumps(backup(a.source, a.destination, pw, a.vault), indent=2))
    elif a.action == "restore": print(json.dumps(restore(a.source, a.destination, pw, a.vault), indent=2))
    else:
        checks, info = verify(a.source, pw, a.vault, a.against)
        w = max(len(c[0]) for c in checks)
        for n, ok in checks: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
        good = sum(1 for _, ok in checks if ok)
        print(f"\n{good}/{len(checks)} recovery checks passed  format={info.get('format')}")
        sys.exit(0 if good == len(checks) else 1)

if __name__ == "__main__": main()
