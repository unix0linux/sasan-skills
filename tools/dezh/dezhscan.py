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
    "ECDSA":    ("Shor", "critical", "ML-DSA (FIPS 204)"),
    "ECDH":     ("Shor", "critical", "ML-KEM (FIPS 203)"),
    "Ed25519":  ("Shor", "critical", "ML-DSA (FIPS 204) or SLH-DSA (FIPS 205)"),
    "Ed448":    ("Shor", "critical", "ML-DSA (FIPS 204)"),
    "X25519":   ("Shor", "critical", "ML-KEM (FIPS 203)"),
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


def _ssh_algorithm(line: bytes):
    m = _SSH_PUB.match(line.strip())
    if not m:
        return None
    kind = m.group(1).decode()
    mapping = {"ssh-rsa": "RSA", "ssh-ed25519": "Ed25519", "ssh-dss": "DSA"}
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


def _pem_algorithm(label: bytes, body: bytes):
    """Identify from the PEM label, and from the DER when the label is generic."""
    lab = label.decode()
    if "RSA" in lab:
        return "RSA", None
    if lab.startswith("DSA"):
        return "DSA", None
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
        # OIDs, matched as raw DER bytes so no X.509 parser is needed.
        oids = {
            b"\x2a\x86\x48\x86\xf7\x0d\x01\x01\x01": ("RSA", None),
            b"\x2a\x86\x48\xce\x3d\x02\x01":         ("ECDSA", None),
            b"\x2b\x65\x70":                         ("Ed25519", 256),
            b"\x2b\x65\x71":                         ("Ed448", 448),
            b"\x2a\x86\x48\xce\x38\x04\x01":         ("DSA", None),
            b"\x2b\x81\x04\x00\x0a":                 ("secp256k1", 256),
            b"\x2a\x86\x48\xce\x3d\x03\x01\x07":     ("ECDSA", 256),
            b"\x2b\x81\x04\x00\x22":                 ("ECDSA", 384),
            b"\x2b\x81\x04\x00\x23":                 ("ECDSA", 521),
        }
        best = (None, None)
        for oid, who in oids.items():
            if oid in der:
                # a named curve is more specific than the generic EC OID
                if who[1] is not None or best[0] is None:
                    best = who
        if best[0] == "RSA":
            # the modulus is the first long INTEGER in the structure
            m = re.search(rb"\x02\x82([\x00-\xff]{2})", der)
            if m:
                n = int.from_bytes(m.group(1), "big")
                best = ("RSA", (n - 1) * 8)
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
    have_ssl = subprocess.run(["which", "openssl"], capture_output=True,
                              timeout=30).returncode == 0
    if not have_ssl:
        print("SKIP: openssl is not installed, so no real keys can be generated")
        return 0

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
