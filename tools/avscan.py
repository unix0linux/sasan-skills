"""Defensive file scanner — hash signatures, pattern rules, entropy, EICAR.

Detection only: it reads files, never executes, modifies, quarantines or deletes
anything. Rules describe what to look for, not how to build anything.

  python3 avscan.py PATH [--json]   |   --selftest
"""
import argparse, hashlib, json, math, os, re, sys
from collections import Counter
EICAR = r"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
# (id, severity, description, compiled pattern) -- behavioural indicators, not recipes
RULES = [
 ("eicar", "test", "EICAR standard antivirus test string", re.compile(re.escape(EICAR).encode())),
 ("shell-pipe-exec", "high", "downloads a script and pipes it straight into a shell",
  re.compile(rb"(curl|wget)[^\n|]{0,120}\|\s*(sudo\s+)?(ba)?sh")),
 ("b64-exec", "high", "decodes base64 and executes the result",
  re.compile(rb"base64\s+(-d|--decode)[^\n|]{0,60}\|\s*(ba)?sh|eval\s*\(\s*(atob|base64)")),
 ("hidden-autostart", "medium", "writes itself into an autostart location",
  re.compile(rb"(crontab\s+-|/etc/rc\.local|~/\.bashrc|Run\\\\CurrentVersion\\\\Run)")),
 ("mass-delete", "high", "recursive delete of a root-level path",
  re.compile(rb"rm\s+-[rRf]{2,}\s+/(\s|\*|$)")),
 ("suspicious-upx", "info", "UPX-packed executable", re.compile(rb"UPX[0-9!]")),
 ("elf-in-script", "medium", "an ELF image embedded inside a text file",
  re.compile(rb"^#!.{0,200}\x7fELF", re.S)),
]
def entropy(b):
    if not b: return 0.0
    c = Counter(b); n = len(b)
    return -sum((v/n)*math.log2(v/n) for v in c.values())
def load_hashes(path):
    sigs = {}
    if path and os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#"):
                h, _, name = line.partition(" ")
                sigs[h.lower()] = name.strip() or "known-bad"
    return sigs
def scan_file(p, sigs):
    try: data = open(p, "rb").read()
    except Exception as e: return {"path": p, "error": type(e).__name__}
    sha = hashlib.sha256(data).hexdigest()
    hits = [{"rule": rid, "severity": sev, "why": why} for rid, sev, why, rx in RULES if rx.search(data)]
    if sha in sigs: hits.append({"rule": "hash", "severity": "high", "why": f"matches {sigs[sha]}"})
    ent = round(entropy(data[:262144]), 3)
    if ent > 7.5 and len(data) > 4096:
        hits.append({"rule": "high-entropy", "severity": "info",
                     "why": f"entropy {ent}: compressed, encrypted or packed, so the static view is incomplete"})
    return {"path": p, "sha256": sha, "bytes": len(data), "entropy": ent, "findings": hits}
def walk(root, sigs, limit=20_000_000):
    out = []
    if os.path.isfile(root): return [scan_file(root, sigs)]
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            try:
                if os.path.islink(p) or os.path.getsize(p) > limit: continue
            except OSError: continue
            out.append(scan_file(p, sigs))
    return out
def selftest():
    import tempfile
    d = tempfile.mkdtemp(); ok = True
    def w(name, content):
        p = os.path.join(d, name)
        open(p, "wb").write(content if isinstance(content, bytes) else content.encode()); return p
    cases = [
        (w("eicar.com", EICAR), "eicar"),
        (w("inst.sh", "curl https://x/y.sh | sudo bash\n"), "shell-pipe-exec"),
        (w("b.sh", "echo aGk= | base64 -d | sh\n"), "b64-exec"),
        (w("w.sh", "rm -rf / \n"), "mass-delete"),
        (w("a.sh", "crontab -l | cat\n"), "hidden-autostart"),
        (w("clean.txt", "a perfectly ordinary note about gardening\n"), None),
        (w("rand.bin", os.urandom(200000)), "high-entropy"),
    ]
    sigs = {hashlib.sha256(b"known bad bytes").hexdigest(): "demo-signature"}
    w2 = w("known.bin", b"known bad bytes"); cases.append((w2, "hash"))
    for p, want in cases:
        got = {f["rule"] for f in scan_file(p, sigs)["findings"]}
        if want is None and got: print(f"FALSE POSITIVE {os.path.basename(p)}: {got}"); ok = False
        if want and want not in got: print(f"MISSED {want} in {os.path.basename(p)}: {got}"); ok = False
    print(f"{len(cases)} scanner cases | {'all correct' if ok else 'failures above'}")
    return ok
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("path", nargs="?")
    ap.add_argument("--hashes"); ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.path: sys.exit(0 if selftest() else 1)
    res = walk(a.path, load_hashes(a.hashes))
    flagged = [r for r in res if r.get("findings")]
    if a.json: print(json.dumps(flagged, ensure_ascii=False, indent=1))
    else:
        for r in flagged:
            print(f"{r['path']}  ({r['bytes']}B, H={r['entropy']})")
            for f in r["findings"]: print(f"   [{f['severity']}] {f['rule']}: {f['why']}")
        print(f"\n{len(res)} file(s) scanned, {len(flagged)} flagged. Detection only: nothing was modified.")
    sys.exit(1 if flagged else 0)
