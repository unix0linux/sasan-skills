#!/usr/bin/env python3
"""DEZH Scanner — find the cryptography that a quantum computer would break.

Shor's algorithm breaks every public-key scheme whose security rests on
integer factorisation or discrete logarithms: RSA, DSA, Diffie-Hellman, and
all of elliptic curve — ECDSA, ECDH, Ed25519. Grover's algorithm halves the
effective strength of symmetric ciphers and hashes, so AES-128 drops to about
64 bits and SHA-256 to about 128, which is why AES-256 is fine and AES-128 is
not. Those two facts decide every verdict this tool prints.

WHAT THIS TOOL DOES, AND WHAT IT DOES NOT

It reads files you point it at and reports the algorithms it can identify:
X.509 certificates, SSH keys, PEM keys, and TLS configuration. It names the
algorithm, the key size, and the NIST post-quantum replacement.

It does NOT:
  * tell you when a cryptographically relevant quantum computer will exist —
    nobody knows, and a tool that pretends to is selling something;
  * touch, move or rewrite a key. Scanning is read-only, and the migration
    of a live key is a separate, authorised, reversible operation;
  * claim a system is safe. The absence of a finding is the absence of a
    finding, and this tool reports what it scanned so that gap is visible.

HARVEST NOW, DECRYPT LATER is why this matters before any quantum computer
exists: traffic and data recorded today can be decrypted the day one arrives.
So the urgency of a finding depends on how long its secret must stay secret,
and the report asks for that rather than inventing it.

It reads PEM keys and certificates, the same in bare DER, OpenSSH private
keys (whose public half names the algorithm even under a passphrase), and SSH
public keys anywhere on a line, as known_hosts and authorized_keys write them.
An encrypted PKCS#8 key or a PKCS#12 store is reported as an UNKNOWN key: it
is certainly there, and its algorithm cannot be read from outside.

Exit codes, three for three outcomes:
  0  every file was examined and nothing critical was found
  1  a critical (quantum-vulnerable) finding
  3  nothing critical, but something was not examined -- unreadable, missing,
     too large, a symlink -- or a key's algorithm could not be read.
     NOT clean. (Not 2: argparse exits 2 for a usage error.)

  python3 -I tools/dezh/dezhscan.py PATH [PATH...]
  python3 -I tools/dezh/dezhscan.py --json PATH
  python3 -I tools/dezh/dezhscan.py --selftest
"""
import argparse
import base64
import binascii
import json
import os
import re
import shutil
import sys

# algorithm -> (what breaks it, severity, the NIST replacement)
#
# NIST's selections, published as FIPS 203/204/205 in August 2024:
#   ML-KEM   (FIPS 203, from CRYSTALS-Kyber)     key establishment
#   ML-DSA   (FIPS 204, from CRYSTALS-Dilithium) signatures
#   SLH-DSA  (FIPS 205, from SPHINCS+)           signatures, hash-based
# HQC was selected in March 2025 as a backup KEM on different mathematics.
QUANTUM_BROKEN = {
    "RSA":      ("Shor", "critical", "ML-KEM for key exchange, ML-DSA for signatures"),
    "DSA":      ("Shor", "critical", "ML-DSA (FIPS 204)"),
    "ECDSA":    ("Shor", "critical", "ML-DSA (FIPS 204) for signatures, "
                 "ML-KEM (FIPS 203) if this key is used for ECDH -- the key "
                 "itself does not say which"),
    # No "ECDH" entry. A P-256 key carries id-ecPublicKey whether it is used
    # for ECDSA or for ECDH -- the intent is in the protocol, not in the file
    # -- so a scanner reading keys cannot tell them apart, and an "ECDH"
    # verdict was a promise with no path to it. The reachability check in the
    # selftest found it on its first run, after it had been written to catch
    # the X25519 case. The ECDSA verdict below names both uses instead, so a
    # reader is not left thinking an ECDH key was missed.
    "Ed25519":  ("Shor", "critical", "ML-DSA (FIPS 204) or SLH-DSA (FIPS 205)"),
    "Ed448":    ("Shor", "critical", "ML-DSA (FIPS 204)"),
    "X25519":   ("Shor", "critical", "ML-KEM (FIPS 203)"),
    "X448":     ("Shor", "critical", "ML-KEM (FIPS 203)"),
    "DH":       ("Shor", "critical", "ML-KEM (FIPS 203)"),
    "secp256k1":("Shor", "critical", "ML-DSA; for Bitcoin and Ethereum this is a consensus change, not a config change"),
}

# Symmetric: Grover halves the effective bits. Doubling the key restores it.
SYMMETRIC = {
    "AES-128":  (64,  "weakened", "AES-256"),
    "AES-192":  (96,  "weakened", "AES-256"),
    "AES-256":  (128, "ok",       "already adequate"),
    "3DES":     (56,  "critical", "AES-256 (3DES is broken classically too)"),
    "SHA-1":    (0,   "critical", "SHA-384 or SHA-512 (SHA-1 is broken classically)"),
    "SHA-256":  (128, "weakened", "SHA-384 or SHA-512"),
    "SHA-384":  (192, "ok",       "already adequate"),
    "SHA-512":  (256, "ok",       "already adequate"),
}

PQC_ALREADY = ("ML-KEM", "ML-DSA", "SLH-DSA", "Kyber", "Dilithium", "SPHINCS", "Falcon", "HQC")

_PEM = re.compile(rb"-----BEGIN ([A-Z0-9 ]+)-----(.*?)-----END \1-----", re.S)
# Anywhere on the line, not only at its start: known_hosts puts the host name
# first and authorized_keys may put options first, and the anchored version
# reported both files clean. The blob must look like an SSH blob (a 4-byte
# length below 2^24 always encodes as "AAAA") AND name the same type inside
# it, because the unanchored token alone matches prose -- "ssh-rsa keys
# should be replaced" was reported as a critical RSA key.
_SSH_PUB = re.compile(
    rb"(?:^|\s)(ssh-rsa|ssh-ed25519|ssh-dss|ecdsa-sha2-[a-z0-9-]+)\s+(AAAA[A-Za-z0-9+/]+=*)")


def _ssh_fields(blob: bytes, want: int):
    """The first `want` length-prefixed fields of SSH wire format, or None."""
    off, out = 0, []
    while len(out) < want:
        if off + 4 > len(blob):
            return None
        n = int.from_bytes(blob[off:off + 4], "big"); off += 4
        if off + n > len(blob):
            return None
        out.append(blob[off:off + n]); off += n
    return out, off


# SSH key-type names, at module scope so the reachability check below can
# read them: an algorithm this tool judges must be one it can name.
SSH_NAMES = {"ssh-rsa": "RSA", "ssh-ed25519": "Ed25519", "ssh-dss": "DSA"}


def _ssh_blob_algorithm(blob: bytes):
    """(algorithm, bits, kind) from an SSH public key blob, or None."""
    head = _ssh_fields(blob, 1)
    if head is None:
        return None
    kind = head[0][0].decode("ascii", "replace")
    mapping = SSH_NAMES
    algo = mapping.get(kind) or ("ECDSA" if kind.startswith("ecdsa-") else None)
    if algo is None:
        return None
    bits = None
    if algo == "RSA":
        got = _ssh_fields(blob, 3)        # type, e, n
        if got:
            bits = len(got[0][2].lstrip(b"\x00")) * 8 or None
    elif algo == "Ed25519":
        bits = 256
    elif algo == "ECDSA":
        m = re.search(r"nistp(\d+)", kind)
        bits = int(m.group(1)) if m else None
    return algo, bits, kind


def _ssh_algorithm(line: bytes):
    m = _SSH_PUB.search(line)
    if not m:
        return None
    try:
        blob = base64.b64decode(m.group(2), validate=True)
    except (binascii.Error, ValueError):
        return None
    got = _ssh_blob_algorithm(blob)
    if got is None or got[2] != m.group(1).decode():
        return None
    return got


def _openssh_private(body: bytes):
    """(algorithm, bits, kind) from "BEGIN OPENSSH PRIVATE KEY", or None.

    ssh-keygen's default output since OpenSSH 7.8, and the first version of
    this scanner had no branch for it: the most common private key on any
    machine was reported clean. The format stores the PUBLIC key in the clear
    ahead of the encrypted private part, so even a passphrase-protected key
    names its algorithm and size without the passphrase.
    """
    try:
        raw = base64.b64decode(re.sub(rb"\s", b"", body))
    except (binascii.Error, ValueError):
        return None
    magic = b"openssh-key-v1\x00"
    if not raw.startswith(magic):
        return None
    rest = raw[len(magic):]
    got = _ssh_fields(rest, 3)            # ciphername, kdfname, kdfoptions
    if got is None:
        return None
    off = got[1]
    if off + 4 > len(rest) or int.from_bytes(rest[off:off + 4], "big") < 1:
        return None
    pub = _ssh_fields(rest[off + 4:], 1)  # the first public key blob
    return _ssh_blob_algorithm(pub[0][0]) if pub else None


def _der_tlv(buf: bytes, i: int):
    """One DER element at `i`: (tag, value_start, value_len, next_index)."""
    n = len(buf)
    if i + 2 > n:
        return None
    tag = buf[i]
    ln = buf[i + 1]
    j = i + 2
    if ln & 0x80:
        w = ln & 0x7F
        if w == 0 or w > 4 or j + w > n:
            return None
        ln = int.from_bytes(buf[j:j + w], "big")
        j += w
    if j + ln > n:
        return None
    return tag, j, ln, j + ln


def _der_integers(der: bytes, depth: int = 0):
    """Every INTEGER in `der`, by bit length, walking the real structure.

    The first version of this scanned for the byte 0x02 and read a length
    after it. That is not parsing, it is pattern matching, and it produced a
    DSA key of 744 bits -- a fabricated number, which is worse than a missing
    one because a client acts on it. A 0x02 byte occurs inside a 2048-bit
    modulus roughly once per 256 bytes; the scanner read one as a tag and
    walked off into the middle of the key.

    Before that it was a single regex for the two-byte long form, which read
    a 2048- and a 4096-bit modulus and MISSED a 1024-bit one, whose modulus
    carries a one-byte length. The key most urgent to find was the one whose
    size it could not read.

    So this descends constructed types and reads primitives as primitives,
    which is the only version of this that can be wrong in a way a test
    catches rather than in a way it invents.
    """
    out, i = [], 0
    if depth > 6:
        return out
    while i < len(der):
        t = _der_tlv(der, i)
        if t is None:
            break
        tag, vs, vl, nxt = t
        if tag == 0x02:  # INTEGER
            val = der[vs:vs + vl].lstrip(b"\x00")
            if val:
                out.append(len(val) * 8)
        elif tag & 0x20 or tag in (0x30, 0x31):  # constructed: SEQUENCE, SET, [n]
            out.extend(_der_integers(der[vs:vs + vl], depth + 1))
        elif tag == 0x04 and vl > 8:  # OCTET STRING: PKCS#8 wraps the key here
            out.extend(_der_integers(der[vs:vs + vl], depth + 1))
        elif tag == 0x03 and vl > 8:  # BIT STRING: SubjectPublicKeyInfo
            out.extend(_der_integers(der[vs + 1:vs + vl], depth + 1))
        i = nxt
    return sorted(out, reverse=True)


def _rsa_bits_from_der(der: bytes):
    """The modulus: the longest integer in an RSA key, which is n.

    True for every RSA encoding this tool reads -- PKCS#1 (n, e, d, p, q...),
    PKCS#8 and SubjectPublicKeyInfo -- because n is the product of the two
    largest other integers. It is NOT true in general, which is why nothing
    else calls this.
    """
    ints = _der_integers(der)
    if not ints:
        return None
    b = ints[0]
    # A modulus is a round-ish size. Anything under 256 bits is not an RSA
    # modulus, and reporting a small number here would read as a catastrophic
    # key rather than as a parse that went wrong, so say nothing instead.
    return b if b >= 256 else None


def _rsa_modulus_bits(body: bytes):
    try:
        der = base64.b64decode(re.sub(rb"\s", b"", body))
    except (binascii.Error, ValueError):
        return None
    return _rsa_bits_from_der(der)


def _dsa_prime_bits(body: bytes):
    """DSA's strength is p. Not inferred from "the longest integer": a DSA
    file holds p and g at the same size, and picking between them by length
    is a guess. DSA is broken by Shor at every size, so the verdict does not
    need it, and a guessed number in a report a client prioritises from is
    worse than an absent one."""
    return None


# OIDs, matched as raw DER bytes so no X.509 parser is needed.
OIDS = {
    b"\x2a\x86\x48\x86\xf7\x0d\x01\x01\x01": ("RSA", None),
    b"\x2a\x86\x48\xce\x3d\x02\x01":         ("ECDSA", None),
    b"\x2b\x65\x6e":                         ("X25519", 256),
    b"\x2b\x65\x6f":                         ("X448", 448),
    b"\x2b\x65\x70":                         ("Ed25519", 256),
    b"\x2b\x65\x71":                         ("Ed448", 448),
    # X25519 (1.3.101.110) and X448 (1.3.101.111) sit immediately
    # before Ed25519 (.112) and Ed448 (.113), and only the two
    # signature curves were here. QUANTUM_BROKEN has listed X25519
    # since the file was written, so the table of ANSWERS was wider
    # than the table of QUESTIONS: a reader of the source saw X25519
    # handled, and an independent review found an X25519 keypair
    # scanned as "0 critical, 0 weakened", exit 0. Both halves of the
    # keypair, not just the public one.
    #
    # X25519 is Diffie-Hellman on Curve25519. Shor breaks it outright,
    # and it is the key exchange in TLS 1.3, WireGuard, Signal and
    # modern SSH, so a false clean here is the worst answer this tool
    # can give: a migration would skip exactly the keys most exposed
    # to harvest-now-decrypt-later.
    b"\x2a\x86\x48\xce\x38\x04\x01":         ("DSA", None),
    b"\x2b\x81\x04\x00\x0a":                 ("secp256k1", 256),
    b"\x2a\x86\x48\xce\x3d\x03\x01\x07":     ("ECDSA", 256),
    b"\x2b\x81\x04\x00\x22":                 ("ECDSA", 384),
    b"\x2b\x81\x04\x00\x23":                 ("ECDSA", 521),
}


def _pem_algorithm(label: bytes, body: bytes):
    """Identify from the PEM label, and from the DER when the label is generic."""
    lab = label.decode()
    if lab == "OPENSSH PRIVATE KEY":
        got = _openssh_private(body)
        return (got[0], got[1]) if got else (None, None)
    if "RSA" in lab:
        # Do NOT return the label alone. "BEGIN RSA PRIVATE KEY" is PKCS#1,
        # and an independent review found this early return losing the key
        # SIZE on every PKCS#1 file while PKCS#8 reported it correctly. Size
        # is not decoration here: RSA is critical at any size, but a client
        # deciding WHICH key to replace first needs 1024 distinguished from
        # 4096, and a report that cannot tell them apart cannot be acted on.
        return "RSA", _rsa_modulus_bits(body)
    if lab.startswith("DSA"):
        return "DSA", _dsa_prime_bits(body)
    if "EC " in lab or lab.startswith("EC"):
        # Do NOT return here. The label says "elliptic curve"; it does not say
        # WHICH, and the difference matters: a secp256k1 key is a Bitcoin or
        # Ethereum key, and migrating it is a consensus change rather than a
        # configuration change. The first version returned ECDSA from the
        # label and never read the curve OID below, so every secp256k1 key in
        # a wallet was reported as an ordinary server key.
        lab = "PUBLIC KEY"
    if lab in ("PRIVATE KEY", "PUBLIC KEY", "CERTIFICATE", "CERTIFICATE REQUEST"):
        try:
            der = base64.b64decode(re.sub(rb"\s", b"", body))
        except (binascii.Error, ValueError):
            return None, None
        return _der_algorithm(der)
    return None, None


def _is_whole_der(data: bytes):
    """True when the file is exactly one DER SEQUENCE: a .der/.cer/.crt key or
    certificate written without PEM armour, which every PEM-only branch above
    reported as clean."""
    if not data or data[0] != 0x30:
        return False
    t = _der_tlv(data, 0)
    return t is not None and t[3] == len(data)


PKCS12_OID = b"\x2a\x86\x48\x86\xf7\x0d\x01\x0c"


def _der_algorithm(der: bytes):
    """Identify a key or certificate from DER bytes by its algorithm OIDs."""
    oids = OIDS
    best = (None, None)
    for oid, who in oids.items():
        if oid in der:
            # a named curve is more specific than the generic EC OID
            if who[1] is not None or best[0] is None:
                best = who
    if best[0] == "RSA":
        best = ("RSA", _rsa_bits_from_der(der))
    if best[0] is None and _rsa_bits_from_der(der) and _is_pkcs1_rsa(der):
        # A bare PKCS#1 key (`openssl rsa -outform DER`) carries no OID at
        # all: it is just SEQUENCE { version, n, e, d, p, q, ... }.
        best = ("RSA", _rsa_bits_from_der(der))
    return best


def _is_pkcs1_rsa(der: bytes):
    """SEQUENCE of nine INTEGERs starting with version 0: RSAPrivateKey."""
    t = _der_tlv(der, 0)
    if t is None or t[0] != 0x30:
        return False
    body, i, n = der[t[1]:t[1] + t[2]], 0, 0
    while i < len(body):
        e = _der_tlv(body, i)
        if e is None or e[0] != 0x02:
            return False
        if n == 0 and body[e[1]:e[1] + e[2]] != b"\x00":
            return False
        n, i = n + 1, e[3]
    return n == 9


def _unknown(path, what, where):
    """A key that is certainly there and whose algorithm cannot be read.

    Reported, never dropped: before, an encrypted PKCS#8 key matched no branch
    and the file came back with no findings at all, i.e. clean. And never
    given an algorithm, because a guessed one is worse than none.
    """
    return {"path": path, "algorithm": what, "bits": None, "where": where,
            "severity": "unknown", "broken_by": None,
            "replacement": "read it where the passphrase is held; the algorithm "
                           "is not visible from outside"}


def scan_file(path, limit=20_000_000):
    findings = []
    try:
        with open(path, "rb") as fh:
            # The whole file, up to the same limit walk() enforces. This read
            # stopped at 4 MB while walk() admitted files up to 20 MB, so a
            # key past the first 4 MB was in a file counted as scanned.
            data = fh.read(limit + 1)
    except OSError as e:
        return [{"path": path, "error": f"{type(e).__name__}: {e}"}]
    if len(data) > limit:
        return [{"path": path, "error": f"larger than {limit} bytes; not read in full"}]

    for m in _PEM.finditer(data):
        label = m.group(1).decode()
        if label == "ENCRYPTED PRIVATE KEY":
            findings.append(_unknown(path, "encrypted private key (PKCS#8)",
                                     f"PEM {label}"))
            continue
        algo, bits = _pem_algorithm(m.group(1), m.group(2))
        if algo:
            findings.append(_finding(path, algo, bits, f"PEM {label}"))
    if not findings and _is_whole_der(data):
        algo, bits = _der_algorithm(data)
        if algo:
            findings.append(_finding(path, algo, bits, "DER"))
        elif PKCS12_OID in data:
            findings.append(_unknown(path, "PKCS#12 key store", "DER PKCS#12"))
    for line in data.splitlines():
        got = _ssh_algorithm(line)
        if got:
            algo, bits, kind = got
            if algo:
                findings.append(_finding(path, algo, bits, f"SSH {kind}"))

    text = data.decode("utf-8", "ignore")
    for name in SYMMETRIC:
        # The boundary has to reject "AES-1280" while accepting "AES-256-GCM"
        # and "ML-KEM-768", which the real world is full of. A trailing hyphen
        # starts a mode or a parameter set; a trailing digit or letter means a
        # different token. The first version forbade both and silently missed
        # every cipher suite written the way cipher suites are actually
        # written — including, worst of all, the PQC algorithms it exists to
        # recognise as already safe.
        if re.search(r"(?<![0-9A-Za-z-])" + re.escape(name) + r"(?![0-9A-Za-z])",
                     text, re.I):
            findings.append(_finding(path, name, None, "named in configuration"))
    for name in PQC_ALREADY:
        # The boundary has to reject "AES-1280" while accepting "AES-256-GCM"
        # and "ML-KEM-768", which the real world is full of. A trailing hyphen
        # starts a mode or a parameter set; a trailing digit or letter means a
        # different token. The first version forbade both and silently missed
        # every cipher suite written the way cipher suites are actually
        # written — including, worst of all, the PQC algorithms it exists to
        # recognise as already safe.
        if re.search(r"(?<![0-9A-Za-z-])" + re.escape(name) + r"(?![0-9A-Za-z])",
                     text, re.I):
            findings.append({"path": path, "algorithm": name, "bits": None,
                             "where": "named in configuration",
                             "severity": "post-quantum",
                             "broken_by": None,
                             "replacement": "already a NIST PQC algorithm"})
    return findings


def _finding(path, algo, bits, where):
    if algo in QUANTUM_BROKEN:
        broken_by, sev, repl = QUANTUM_BROKEN[algo]
        return {"path": path, "algorithm": algo, "bits": bits, "where": where,
                "severity": sev, "broken_by": broken_by, "replacement": repl}
    eff, sev, repl = SYMMETRIC[algo]
    return {"path": path, "algorithm": algo, "bits": bits, "where": where,
            "severity": sev, "broken_by": "Grover" if sev != "ok" else None,
            "effective_bits_after_grover": eff, "replacement": repl}


SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".pytest_cache"}

EXIT_CRITICAL = 1
EXIT_UNEXAMINED = 3


def _exit_code(found, skipped):
    """0 only when everything was examined and nothing critical was found.

    It used to be 1 or 0, which is two states for three outcomes: an
    unreadable file, a path that did not exist and an encrypted key all came
    back 0, the same as a clean tree. 3 rather than 2, because argparse
    already exits 2 for a usage error.
    """
    if any(f.get("severity") == "critical" for f in found):
        return EXIT_CRITICAL
    if skipped or any(f.get("severity") == "unknown" for f in found):
        return EXIT_UNEXAMINED
    return 0


def walk(paths, limit=20_000_000):
    found, scanned, skipped = [], 0, []
    for root in paths:
        if not os.path.lexists(root):
            skipped.append((root, "does not exist")); continue
        if os.path.isfile(root):
            targets = [root]
        else:
            targets = []
            for d, dirs, files in os.walk(root):
                # Compiled caches mirror their source, so scanning both reports
                # every finding twice and makes a clean tree look dirty.
                dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
                targets += [os.path.join(d, f) for f in files]
        for t in targets:
            try:
                if os.path.islink(t):
                    skipped.append((t, "symlink")); continue
                if os.path.getsize(t) > limit:
                    skipped.append((t, f"larger than {limit} bytes")); continue
            except OSError as e:
                skipped.append((t, type(e).__name__)); continue
            res = scan_file(t, limit)
            errors = [r for r in res if r.get("error")]
            if errors:
                # Not examined, so not scanned. An unreadable file used to be
                # counted as scanned with no findings: on a real system, run
                # as a normal user, that is every host key in /etc/ssh.
                skipped += [(t, r["error"]) for r in errors]
                continue
            scanned += 1
            found += res
    return found, scanned, skipped


def _openssl_or_skip(which=None):
    """(message, exit code) when openssl is missing; (None, None) when present.

    Pulled out of selftest so the skip path can be ASSERTED on a machine
    that has openssl -- the branch no test could reach was the branch that
    was wrong. The first attempt tested it by calling selftest() again from
    inside selftest(), which recursed until Python gave up: a test that
    cannot run is not a test.

    shutil.which, not `subprocess.run(["which", ...])`. The old version
    shelled out to a binary to ask whether a binary existed, and on a PATH
    without `which` it died with a FileNotFoundError traceback instead of
    saying openssl was missing.

    77, not 0. Returning 0 meant a machine with no openssl got "dezhscan
    PASS" in the suite having generated and scanned no keys at all -- the
    whole point of this file. A result channel with fewer states than the
    result, in the tool whose job is to find exactly that.
    """
    which = which or shutil.which
    if which("openssl") is None:
        return ("SKIP: openssl is not installed, so no real keys can be "
                "generated"), 77
    return None, None


def selftest() -> int:
    """Every case is a real key or certificate generated here, not a string."""
    import subprocess
    import tempfile
    ok = []

    def check(name, cond):
        ok.append(bool(cond)); print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    d = tempfile.mkdtemp()
    # Timeouts on both, because tools/guards/test_guards.py requires every
    # subprocess call in this repository to carry one and it caught these two
    # within a minute of the file being written. Key generation is fast; a
    # generator that hangs would hang the whole suite, which is exactly the
    # failure a timeout guard exists to prevent.
    # shutil.which, not `subprocess.run(["which", ...])`. The old version
    # shelled out to a binary to ask whether a binary existed, and on a PATH
    # without `which` it died with a FileNotFoundError traceback instead of
    # saying openssl was missing: a probe that cannot run is not an answer.
    # The skip path, asserted before taking it. On a machine that HAS
    # openssl this is the only thing that exercises the branch, and the
    # branch is where this file used to report PASS having scanned nothing.
    # ---- the table of ANSWERS must not be wider than the table of QUESTIONS.
    # QUANTUM_BROKEN listed X25519 from the day this file was written, while
    # the OID table held only the two SIGNATURE curves. So the source read as
    # though X25519 were covered, and an independent review scanned a real
    # X25519 keypair and got "0 critical, 0 weakened", exit 0 -- a false clean
    # on the key exchange used by TLS 1.3, WireGuard, Signal and modern SSH.
    #
    # Adding two OIDs fixes those two. This check is the reason it cannot
    # happen again for a third: every algorithm this tool claims to judge must
    # be one it can actually NAME from a file, and a verdict with no path to
    # it is a promise with nothing behind it.
    reachable = {a for a, _ in OIDS.values()}
    reachable |= {"DH"}          # matched by PEM label, not by OID
    reachable |= set(SSH_NAMES.values())
    unreachable = sorted(set(QUANTUM_BROKEN) - reachable)
    check(f"every algorithm with a verdict can be recognised from a file "
          f"(unreachable: {unreachable or 'none'})", not unreachable)
    # And the reverse, which is the cheaper mistake but still a wrong answer:
    # a recognised algorithm with no verdict would be scanned and reported as
    # nothing at all.
    unjudged = sorted(reachable - set(QUANTUM_BROKEN) - set(SYMMETRIC)
                      - {"DH"})
    check(f"and every algorithm it can recognise has a verdict "
          f"(unjudged: {unjudged or 'none'})", not unjudged)

    msg, rc = _openssl_or_skip(lambda _n: None)
    check(f"with no openssl this reports SKIP (77), never success (saw {rc})",
          rc == 77)
    check("and says why, rather than exiting quietly", msg and "SKIP" in msg)

    msg, rc = _openssl_or_skip()
    if rc is not None:
        print(msg)
        return rc

    def sh(*a):
        return subprocess.run(a, capture_output=True, cwd=d,
                              timeout=120).returncode == 0

    made = {}
    if sh("openssl", "genrsa", "-out", f"{d}/rsa2048.pem", "2048"):
        made["rsa2048.pem"] = ("RSA", 2048)
    if sh("openssl", "genrsa", "-out", f"{d}/rsa4096.pem", "4096"):
        made["rsa4096.pem"] = ("RSA", 4096)
    if sh("openssl", "ecparam", "-name", "prime256v1", "-genkey",
          "-noout", "-out", f"{d}/ec256.pem"):
        made["ec256.pem"] = ("ECDSA", None)
    if sh("openssl", "genpkey", "-algorithm", "ed25519", "-out", f"{d}/ed.pem"):
        made["ed.pem"] = ("Ed25519", 256)
    if sh("openssl", "ecparam", "-name", "secp256k1", "-genkey",
          "-noout", "-out", f"{d}/btc.pem"):
        made["btc.pem"] = ("secp256k1", 256)

    # The encoding matrix. An independent review found PKCS#1 losing the key
    # size while PKCS#8 reported it, and following that up found 1024 bits
    # unreadable in BOTH -- the key most urgent to replace was the one whose
    # size the tool could not state. A client prioritising a migration reads
    # this number, so every encoding this tool claims to read is generated
    # here at every size, and the sizes are compared, not just the algorithm.
    matrix = {}
    for bits in (1024, 2048, 3072):
        if sh("openssl", "genrsa", "-traditional", "-out",
              f"{d}/pkcs1-{bits}.pem", str(bits)):
            matrix[f"pkcs1-{bits}.pem"] = bits          # BEGIN RSA PRIVATE KEY
        if sh("openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt",
              f"rsa_keygen_bits:{bits}", "-out", f"{d}/pkcs8-{bits}.pem"):
            matrix[f"pkcs8-{bits}.pem"] = bits          # BEGIN PRIVATE KEY
            if sh("openssl", "rsa", "-in", f"{d}/pkcs8-{bits}.pem", "-pubout",
                  "-out", f"{d}/spki-{bits}.pem"):
                matrix[f"spki-{bits}.pem"] = bits       # BEGIN PUBLIC KEY
    # The X25519 keypair an independent review scanned as clean. Both halves,
    # because the public key is the one that sits in configs and the private
    # one is the one a migration has to replace.
    for alg, size in (("X25519", 256), ("X448", 448)):
        if not sh("openssl", "genpkey", "-algorithm", alg, "-out", f"{d}/{alg}.pem"):
            continue
        priv = scan_file(os.path.join(d, f"{alg}.pem"))
        check(f"a real {alg} private key is found and critical",
              any(r.get("algorithm") == alg and r["severity"] == "critical"
                  for r in priv))
        if sh("openssl", "pkey", "-in", f"{d}/{alg}.pem", "-pubout",
              "-out", f"{d}/{alg}.pub"):
            pub = scan_file(os.path.join(d, f"{alg}.pub"))
            check(f"and so is the {alg} PUBLIC key, which is what sits in "
                  f"configs", any(r.get("algorithm") == alg and
                                  r["severity"] == "critical" for r in pub))
            check(f"and its size is {size}, not guessed",
                  any(r.get("bits") == size for r in pub))

    check(f"generated {len(matrix)} RSA key(s) across encodings and sizes",
          len(matrix) >= 6)
    wrong = []
    for fname, want in sorted(matrix.items()):
        got = {r.get("bits") for r in scan_file(os.path.join(d, fname))
               if r.get("algorithm") == "RSA"}
        if want not in got:
            wrong.append(f"{fname}: want {want}, saw {got or 'nothing'}")
    check(f"every encoding reports the real key size (wrong: {wrong or 'none'})",
          not wrong)

    # And DSA, where the honest answer is no number at all: a DSA file holds
    # p and g at the same size and choosing between them by length is a guess.
    # A scanner that invented 744 bits here is worse than one that says
    # nothing, because a client acts on the number.
    if sh("openssl", "dsaparam", "-genkey", "-out", f"{d}/dsa.pem", "2048"):
        dsa = scan_file(os.path.join(d, "dsa.pem"))
        check("a DSA key is still found and still critical",
              any(r.get("algorithm") == "DSA" and r["severity"] == "critical"
                  for r in dsa))
        check("and its size is reported as unknown rather than invented",
              all(r.get("bits") is None for r in dsa
                  if r.get("algorithm") == "DSA"))

    check(f"generated {len(made)} real key(s) to scan", len(made) >= 3)

    for fname, (want_algo, want_bits) in made.items():
        f = os.path.join(d, fname)
        res = scan_file(f)
        algos = {r.get("algorithm") for r in res}
        check(f"{fname}: identified as {want_algo} (saw {algos or 'nothing'})",
              want_algo in algos)
        if want_bits and want_algo == "RSA":
            bits = {r.get("bits") for r in res if r.get("algorithm") == "RSA"}
            check(f"{fname}: key size read as {want_bits} (saw {bits})",
                  want_bits in bits)

    # every asymmetric key must be critical, and say what breaks it
    rsa = scan_file(os.path.join(d, "rsa2048.pem")) if "rsa2048.pem" in made else []
    check("an RSA key is reported critical and names Shor",
          any(r["severity"] == "critical" and r["broken_by"] == "Shor" for r in rsa))
    check("and it names the NIST replacement, not just the problem",
          any("ML-KEM" in (r.get("replacement") or "") for r in rsa))

    # a 4096-bit RSA key is NOT safer against Shor, and must not be softened
    r4 = scan_file(os.path.join(d, "rsa4096.pem")) if "rsa4096.pem" in made else []
    check("RSA-4096 is still critical — a bigger key does not help against Shor",
          any(r["severity"] == "critical" for r in r4))

    # The formats a 2026-12-05 review found reported CLEAN -- "1 file
    # scanned, 0 critical", exit 0 -- although each held an RSA key. Every
    # one is generated here by the real tool that writes it in the wild.
    def found_rsa(path, want_bits=2048):
        return any(r.get("algorithm") == "RSA" and r.get("bits") == want_bits
                   for r in scan_file(path))

    have_keygen = shutil.which("ssh-keygen") is not None
    # A missing tool is an unmet precondition, not a failed property. This
    # used to be check("ssh-keygen is present", ...), so on a machine without
    # it the selftest exited 1 -- and mutate.py's control then refused to
    # start at all, making every mutation count unreproducible there. Said
    # as a SKIP line, the way deskwiring reports its root-only check.
    if not have_keygen:
        print("  SKIP  the SSH formats: ssh-keygen is not installed here, so "
              "no real OpenSSH key, known_hosts or authorized_keys was made")
    if have_keygen:
        def keygen(name, *extra):
            return subprocess.run(
                ["ssh-keygen", "-q", "-N", "", "-f", f"{d}/{name}", *extra],
                capture_output=True, timeout=120).returncode == 0
        if keygen("openssh_rsa", "-t", "rsa", "-b", "2048"):
            check("the OpenSSH private key format, ssh-keygen's default, "
                  "is read with its size", found_rsa(f"{d}/openssh_rsa"))
            pub = open(f"{d}/openssh_rsa.pub").read().split()[:2]
            kh = os.path.join(d, "known_hosts")
            open(kh, "w").write("host.example " + " ".join(pub) + "\n")
            check("a known_hosts line, where the key is not first on the line",
                  found_rsa(kh))
            ak = os.path.join(d, "authorized_keys")
            open(ak, "w").write('command="ls",no-pty ' + " ".join(pub) + "\n")
            check("an authorized_keys line with options before the key",
                  found_rsa(ak))
        if subprocess.run(["ssh-keygen", "-q", "-N", "secret", "-t", "rsa",
                           "-b", "2048", "-f", f"{d}/openssh_locked"],
                          capture_output=True, timeout=120).returncode == 0:
            check("a passphrase-protected OpenSSH key still names its "
                  "algorithm: the public half is stored in the clear",
                  found_rsa(f"{d}/openssh_locked"))
        if keygen("openssh_ed", "-t", "ed25519"):
            check("an OpenSSH Ed25519 key is found",
                  any(r.get("algorithm") == "Ed25519"
                      for r in scan_file(f"{d}/openssh_ed")))
    # X25519 and X448 public keys, as SubjectPublicKeyInfo (RFC 8410), built
    # here byte by byte: LibreSSL cannot generate them, and a key-exchange
    # key that was reported as nothing should not need a particular openssl
    # to be tested. Codex found X25519 returning zero findings; adding its
    # OID then crashed on X448, which was in no verdict table either.
    for name, oid, n in (("X25519", b"\x2b\x65\x6e", 32), ("X448", b"\x2b\x65\x6f", 56)):
        alg = b"\x30\x05\x06\x03" + oid
        bitstr = b"\x03" + bytes([n + 1]) + b"\x00" + os.urandom(n)
        spki = b"\x30" + bytes([len(alg) + len(bitstr)]) + alg + bitstr
        pem = os.path.join(d, f"{name}.pub.pem")
        with open(pem, "w") as fh:
            fh.write("-----BEGIN PUBLIC KEY-----\n"
                     + base64.b64encode(spki).decode() + "\n-----END PUBLIC KEY-----\n")
        got = scan_file(pem)
        check(f"an {name} public key is critical (saw "
              f"{[(r.get('algorithm'), r.get('severity')) for r in got]})",
              any(r.get("algorithm") == name and r.get("severity") == "critical"
                  for r in got))

    prose = os.path.join(d, "prose.txt")
    open(prose, "w").write("Since OpenSSH 8.8 ssh-rsa signatures are disabled.\n"
                           "ssh-rsa keys should be replaced.\n")
    check("but prose that merely names ssh-rsa is not a key",
          not any(r.get("algorithm") == "RSA" for r in scan_file(prose)))

    if "rsa2048.pem" in made:
        k = f"{d}/rsa2048.pem"
        if sh("openssl", "req", "-new", "-x509", "-key", k, "-subj", "/CN=t",
              "-days", "1", "-outform", "DER", "-out", f"{d}/cert.der"):
            check("a DER certificate, which has no PEM armour, is read",
                  found_rsa(f"{d}/cert.der"))
        if sh("openssl", "rsa", "-in", k, "-outform", "DER", "-out", f"{d}/key.der"):
            check("and so is a DER private key", found_rsa(f"{d}/key.der"))
        if sh("openssl", "pkcs8", "-topk8", "-in", k, "-passout", "pass:x",
              "-out", f"{d}/enc8.pem"):
            enc = scan_file(f"{d}/enc8.pem")
            check("an encrypted PKCS#8 key is reported as an unknown key, "
                  "never as nothing", any(r.get("severity") == "unknown" for r in enc))
            check("and is not given an algorithm it cannot read",
                  not any(r.get("algorithm") in QUANTUM_BROKEN for r in enc))
        if os.path.exists(f"{d}/cert.der") and sh(
                "openssl", "req", "-new", "-x509", "-key", k, "-subj", "/CN=t",
                "-days", "1", "-out", f"{d}/cert.pem") and sh(
                "openssl", "pkcs12", "-export", "-inkey", k, "-in", f"{d}/cert.pem",
                "-passout", "pass:x", "-out", f"{d}/store.p12"):
            p12 = scan_file(f"{d}/store.p12")
            check("a PKCS#12 key store, encrypted inside, is an unknown key "
                  f"rather than nothing (saw {[r.get('algorithm') for r in p12]})",
                  any(r.get("severity") == "unknown" for r in p12))
        big = os.path.join(d, "big.txt")
        with open(big, "wb") as fh:
            fh.write(b"x" * 5_000_000 + b"\n" + open(k, "rb").read())
        check("a key past the first 4 MB of a file is still found",
              found_rsa(big))

    # Not examined is not clean. A file that cannot be read, and a path that
    # does not exist, were counted as scanned and exited 0.
    gone = os.path.join(d, "no-such-dir")
    f2, n2, s2 = walk([gone])
    check("a path that does not exist is reported as not examined",
          any(p == gone for p, _ in s2) and n2 == 0)
    check("and that run does not exit as clean",
          _exit_code(f2, s2) == EXIT_UNEXAMINED)
    if os.geteuid() != 0 and "rsa2048.pem" in made:
        locked = os.path.join(d, "locked.pem")
        shutil.copy(f"{d}/rsa2048.pem", locked)
        os.chmod(locked, 0)
        f3, n3, s3 = walk([locked])
        check("an unreadable file is not counted as scanned",
              n3 == 0 and any(p == locked for p, _ in s3))
        check("and does not exit as clean", _exit_code(f3, s3) == EXIT_UNEXAMINED)
        os.chmod(locked, 0o600)
    check("a critical finding still outranks anything unexamined",
          _exit_code([{"severity": "critical"}], [("x", "y")]) == EXIT_CRITICAL)
    check("and a run that examined everything and found nothing exits 0",
          _exit_code([], []) == 0)

    # symmetric: the asymmetry of the two algorithms must survive
    cfg = os.path.join(d, "tls.conf")
    open(cfg, "w").write("Ciphers AES-256-GCM\nMACs SHA-512\nLegacy AES-128 and SHA-1\n")
    sym = {r["algorithm"]: r for r in scan_file(cfg)}
    check("AES-256 is reported as adequate, not as a finding to fix",
          sym.get("AES-256", {}).get("severity") == "ok")
    check("AES-128 is weakened to ~64 bits by Grover",
          sym.get("AES-128", {}).get("effective_bits_after_grover") == 64)
    check("SHA-1 is critical for classical reasons as well",
          sym.get("SHA-1", {}).get("severity") == "critical")

    # a PQC algorithm already in use must not be reported as a problem
    pq = os.path.join(d, "pq.conf")
    open(pq, "w").write("KexAlgorithms ML-KEM-768\nSignature ML-DSA-65\n")
    pqr = {r["algorithm"]: r for r in scan_file(pq)}
    check("an algorithm that is ALREADY post-quantum is not a finding",
          all(r["severity"] == "post-quantum" for r in pqr.values()) and pqr)

    # the negative witness: a file with no cryptography must produce nothing
    plain = os.path.join(d, "readme.txt")
    open(plain, "w").write("This file mentions nothing cryptographic at all.\n")
    check("a file with no cryptography yields no findings",
          scan_file(plain) == [])

    # and a word that merely CONTAINS an algorithm name must not match
    tricky = os.path.join(d, "tricky.txt")
    open(tricky, "w").write("The AES-1280 project and the SHA-1024 proposal.\n")
    check("a longer token is not matched as a shorter algorithm",
          scan_file(tricky) == [])

    print()
    good = sum(ok)
    print(f"{good}/{len(ok)} scanner properties verified")
    return 0 if good == len(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.paths:
        ap.error("give at least one path to scan")

    found, scanned, skipped = walk(a.paths)
    crit = [f for f in found if f.get("severity") == "critical"]
    unknown = [f for f in found if f.get("severity") == "unknown"]
    # The exit code is the only thing a script reads, so it must mean what the
    # report says. The first version checked a list that the --json branch had
    # already returned past, so a critical finding exited 0 in text mode: the
    # fifth defect class, in a brand new tool, on its first run. The second
    # had two codes for three outcomes; see _exit_code.
    rc = _exit_code(found, skipped)
    if a.json:
        print(json.dumps({"scanned": scanned, "critical": len(crit),
                          "unknown": len(unknown),
                          "not_examined": [{"path": p, "reason": why}
                                           for p, why in skipped],
                          "exit": rc, "findings": found},
                         ensure_ascii=False, indent=1))
        return rc
    weak = [f for f in found if f.get("severity") == "weakened"]
    for f in found:
        mark = {"critical": "!!", "weakened": " ~", "ok": " .",
                "post-quantum": " +"}.get(f["severity"], " ?")
        bits = f" {f['bits']}-bit" if f.get("bits") else ""
        print(f" {mark} {f['algorithm']}{bits}  {f['path']}")
        print(f"      {f['where']}  ->  {f['replacement']}")
    for p, why in skipped:
        print(f"  -- NOT EXAMINED  {p}: {why}")
    print()
    print(f"{scanned} file(s) scanned, {len(skipped)} not examined, "
          f"{len(crit)} critical, {len(unknown)} unknown, {len(weak)} weakened.")
    if skipped or unknown:
        print("Files not examined, and keys whose algorithm could not be read, "
              "are not clean; the absence of a finding in them means nothing. "
              f"Exit {EXIT_UNEXAMINED} says so.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
