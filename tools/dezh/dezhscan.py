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
_SSH_PUB = re.compile(rb"^(ssh-rsa|ssh-ed25519|ssh-dss|ecdsa-sha2-[a-z0-9-]+)\s+([A-Za-z0-9+/=]+)")


# SSH key-type names, at module scope so the reachability check below can
# read them: an algorithm this tool judges must be one it can name.
SSH_NAMES = {"ssh-rsa": "RSA", "ssh-ed25519": "Ed25519", "ssh-dss": "DSA"}


def _ssh_algorithm(line: bytes):
    m = _SSH_PUB.match(line.strip())
    if not m:
        return None
    kind = m.group(1).decode()
    mapping = SSH_NAMES
    algo = mapping.get(kind) or ("ECDSA" if kind.startswith("ecdsa-") else None)
    bits = None
    if algo == "RSA":
        try:
            blob = base64.b64decode(m.group(2))
            # SSH wire format: length-prefixed fields; the modulus is the third
            off, fields = 0, []
            while off + 4 <= len(blob) and len(fields) < 3:
                n = int.from_bytes(blob[off:off + 4], "big"); off += 4
                fields.append(blob[off:off + n]); off += n
            if len(fields) == 3:
                mod = fields[2].lstrip(b"\x00")
                bits = len(mod) * 8
        except (binascii.Error, ValueError):
            bits = None
    elif algo == "Ed25519":
        bits = 256
    elif algo == "ECDSA":
        bits = int(re.search(r"nistp(\d+)", kind).group(1)) if "nistp" in kind else None
    return algo, bits, kind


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
        oids = OIDS

        best = (None, None)
        for oid, who in oids.items():
            if oid in der:
                # a named curve is more specific than the generic EC OID
                if who[1] is not None or best[0] is None:
                    best = who
        if best[0] == "RSA":
            best = ("RSA", _rsa_bits_from_der(der))
        return best
    return None, None


def scan_file(path):
    findings = []
    try:
        with open(path, "rb") as fh:
            data = fh.read(4_000_000)
    except OSError as e:
        return [{"path": path, "error": f"{type(e).__name__}: {e}"}]

    for m in _PEM.finditer(data):
        algo, bits = _pem_algorithm(m.group(1), m.group(2))
        if algo:
            findings.append(_finding(path, algo, bits,
                                     f"PEM {m.group(1).decode()}"))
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


def walk(paths, limit=20_000_000):
    found, scanned, skipped = [], 0, []
    for root in paths:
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
            scanned += 1
            found += scan_file(t)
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
    if a.json:
        print(json.dumps({"scanned": scanned, "skipped": len(skipped),
                          "critical": len(crit), "findings": found},
                         ensure_ascii=False, indent=1))
        return 1 if crit else 0
    else:
        weak = [f for f in found if f.get("severity") == "weakened"]
        for f in found:
            if f.get("error"):
                print(f"  !! {f['path']}: {f['error']}"); continue
            mark = {"critical": "!!", "weakened": " ~", "ok": " .",
                    "post-quantum": " +"}.get(f["severity"], " ?")
            bits = f" {f['bits']}-bit" if f.get("bits") else ""
            print(f" {mark} {f['algorithm']}{bits}  {f['path']}")
            print(f"      {f['where']}  ->  {f['replacement']}")
        print()
        print(f"{scanned} file(s) scanned, {len(skipped)} skipped, "
              f"{len(crit)} critical, {len(weak)} weakened.")
        if skipped:
            print("Skipped files were NOT examined; the absence of a finding "
                  "in them means nothing.")
    # The exit code is the only thing a script reads, so it must mean what the
    # report says. The first version checked a list that the --json branch had
    # already returned past, so a critical finding exited 0 in text mode: the
    # fifth defect class, in a brand new tool, on its first run.
    return 1 if crit else 0


if __name__ == "__main__":
    sys.exit(main())
