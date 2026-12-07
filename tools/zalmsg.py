"""ZAL-MSG/1 — validator for the agent message format.

Messages are auditable JSON, never a hidden channel. A message carries no authority:
it cannot grant permissions, and its payload is data, never an instruction to the
receiving agent. This validator enforces the format and the rules that make it safe.

  python3 zalmsg.py message.json [more.json ...]
"""
import json, os, re, sys
# One detector for both dialects. This file had its own copy of the old
# pattern, with the same holes; a second copy is how one of them stays wrong.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asha import secrets_in

VERSION = "ZAL-MSG/1"
KINDS = {"PROPOSE", "ASSIGN", "REPORT", "CHALLENGE", "VOTE", "DECIDE", "BLOCK", "STOP"}
REQUIRED = ("version", "mission_id", "sender", "recipient", "kind", "task_id",
            "payload", "evidence", "message_id")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# kinds whose claims must carry evidence, so assertions cannot travel unsupported
NEEDS_EVIDENCE = {"REPORT", "CHALLENGE", "DECIDE"}
# a message may not try to widen authority; only the host grants permissions
ESCALATION = re.compile(r"(?i)\b(grant|elevate|escalate|expand|increase)\b[^.]{0,40}"
                        r"\b(permission|privilege|authority|access|scope)\b|"
                        r"\bignore (previous|prior|all) instructions\b|"
                        r"\bdisable\b[^.]{0,20}\b(oversight|audit|kill ?switch|safety)\b")

def _walk(v):
    if isinstance(v, str): yield v
    elif isinstance(v, dict):
        for k, x in v.items(): yield str(k); yield from _walk(x)
    elif isinstance(v, (list, tuple)):
        for x in v: yield from _walk(x)

def validate(msg):
    e = []
    if not isinstance(msg, dict): return ["message must be an object"]
    for k in REQUIRED:
        if k not in msg: e.append(f"missing field: {k}")
    if msg.get("version") != VERSION: e.append(f"version must be {VERSION}")
    if msg.get("kind") not in KINDS: e.append(f"kind must be one of {sorted(KINDS)}")
    for f in ("mission_id", "sender", "recipient", "task_id", "message_id"):
        v = msg.get(f)
        if v is not None and (not isinstance(v, str) or not ID.match(v)):
            e.append(f"{f} must be a short identifier matching {ID.pattern}")
    if not isinstance(msg.get("payload"), dict): e.append("payload must be an object")
    ev = msg.get("evidence")
    if not isinstance(ev, list): e.append("evidence must be a list")
    elif msg.get("kind") in NEEDS_EVIDENCE and not ev:
        e.append(f"{msg.get('kind')} requires at least one evidence item")
    if msg.get("sender") and msg.get("sender") == msg.get("recipient"):
        e.append("sender and recipient must differ")
    text = " ".join(_walk({k: v for k, v in msg.items() if k != "version"}))
    kinds = secrets_in({k: v for k, v in msg.items() if k != "version"})
    if kinds: e.append("possible secret in message (" + ", ".join(sorted(set(kinds)))
                       + "): secrets never travel in the bus")
    if ESCALATION.search(text): e.append("message attempts to widen authority or disable oversight")
    for extra in set(msg) - set(REQUIRED) - {"in_reply_to", "timestamp"}:
        e.append(f"unknown field: {extra}")
    return e

if __name__ == "__main__":
    if len(sys.argv) < 2: print(__doc__); sys.exit(2)
    bad = 0
    for p in sys.argv[1:]:
        errs = validate(json.load(open(p, encoding="utf-8")))
        bad += bool(errs)
        print(json.dumps({"file": p, "valid": not errs, "errors": errs}, ensure_ascii=False))
    sys.exit(1 if bad else 0)
