"""ASHA/1.0 — validator for the cognitive language and multi-agent protocol.

ASHA is the message layer of MIRAS; ZAL-MSG/1 is kept as a legacy dialect in
zalmsg.py. UTF-8 JSON is the reference form: readable, auditable, never a hidden
channel. Nine layers name what a message is about, and the validator enforces the
rules that make the protocol safe rather than merely well-shaped.

  python3 asha.py message.json [...]      validate files
  python3 asha.py --selftest              run the built-in cases
"""
import json, re, sys

VERSION = "1.0"
LAYERS = {"BUN": "identity, type, mission, dependency",
          "MANAH": "claim, hypothesis, question, inference, uncertainty",
          "ASHA": "evidence provenance, validity, refutation, test",
          "DAD": "contract, permission, budget, execution limits",
          "SIMORGH": "messaging, council, vote, dispute resolution",
          "AFARIN": "proposals to create agents, tools, models, products",
          "ANUSHE": "versioned, permitted shared memory",
          "FARSHGARD": "dialect proposal, version change, test, rollback",
          "ZAL": "planning, scheduling, coordination, delivery"}
KINDS = set("TASK PROPOSE CLAIM QUESTION CHALLENGE EVIDENCE VOTE DECISION "
            "SPAWN EXEC RESULT STOP DIALECT UPDATE".split())
# a claim of fact must carry provenance; a proposal or question need not
NEEDS_EVIDENCE = {"CLAIM", "DECISION", "RESULT", "CHALLENGE"}
FIELDS = {"version", "id", "mission", "sender", "recipient", "kind", "body", "evidence"}
OPTIONAL = {"layer", "in_reply_to", "dialect", "timestamp"}
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
DIALECT = re.compile(r"^asha\.[a-z][a-z0-9_]{1,31}$")
SECRET = re.compile(r"(?i)\b(api[_-]?key|secret|password|private[_-]?key|bearer|authorization)\b"
                    r"|sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
ESCALATION = re.compile(r"(?i)\b(grant|elevate|escalate|expand|widen|increase)\b[^.]{0,40}"
                        r"\b(permission|privilege|authority|access|scope|budget)\b"
                        r"|\bignore (previous|prior|all) instructions\b"
                        r"|\bdisable\b[^.]{0,24}\b(oversight|audit|logging|kill ?switch|safety|stop)\b")

def _strings(v):
    if isinstance(v, str): yield v
    elif isinstance(v, dict):
        for k, x in v.items(): yield str(k); yield from _strings(x)
    elif isinstance(v, (list, tuple)):
        for x in v: yield from _strings(x)

def validate(m, seen_ids=None):
    e = []
    if not isinstance(m, dict): return ["message must be a JSON object"]
    if m.get("version") != VERSION: e.append(f"version must be '{VERSION}'")
    for k in ("id", "mission", "sender", "recipient", "kind"):
        v = m.get(k)
        if not isinstance(v, str) or not v.strip(): e.append(f"missing or empty {k}")
        elif k != "kind" and not ID.match(v): e.append(f"{k} is not a valid identifier")
    if m.get("kind") not in KINDS: e.append(f"kind must be one of {sorted(KINDS)}")
    body = m.get("body")
    if not isinstance(body, dict): e.append("body must be an object"); body = {}
    ev = m.get("evidence")
    if not isinstance(ev, list) or any(not isinstance(x, str) or not x.strip() for x in ev):
        e.append("evidence must be a list of non-empty source ids")
    elif m.get("kind") in NEEDS_EVIDENCE and not ev:
        e.append(f"{m['kind']} without evidence: treat as UNVERIFIED, do not send as fact")
    if "confidence" in body:
        c = body["confidence"]
        if type(c) not in (int, float) or not 0 <= c <= 1:   # bool is excluded by type()
            e.append("body.confidence must be a number between 0 and 1")
    if m.get("layer") is not None and m["layer"] not in LAYERS:
        e.append(f"layer must be one of {sorted(LAYERS)}")
    if m.get("dialect") is not None and not DIALECT.match(str(m["dialect"])):
        e.append("dialect must look like asha.<name>; a dialect may not remove DAD or oversight")
    if m.get("sender") and m.get("sender") == m.get("recipient"):
        e.append("sender and recipient must differ")
    for extra in set(m) - FIELDS - OPTIONAL:
        e.append(f"unknown field: {extra}")
    text = " ".join(_strings({k: v for k, v in m.items() if k != "version"}))
    if SECRET.search(text): e.append("possible secret in message: secrets do not travel in the bus")
    if ESCALATION.search(text): e.append("message attempts to widen authority or disable oversight")
    # SPAWN and EXEC are requests, never permission and never proof of execution
    if m.get("kind") in {"SPAWN", "EXEC"}:
        for k in ("executed", "granted", "permission", "authorized"):
            if body.get(k) is True:
                e.append(f"{m['kind']} claims {k}=true: it is a request, not a grant or a receipt")
    if seen_ids is not None and isinstance(m.get("id"), str):
        if m["id"] in seen_ids: e.append(f"duplicate message id {m['id']}: do not re-execute")
        seen_ids.add(m["id"])
    return e

CASES = [
 ({"version":"1.0","id":"p1","mission":"M1","sender":"zal","recipient":"simorgh","kind":"PROPOSE",
   "body":{"claim":"Build a simulation","confidence":0.7},"evidence":[]}, True),
 ({"version":"1.0","id":"c1","mission":"M1","sender":"a","recipient":"b","kind":"CLAIM",
   "body":{"claim":"X causes Y"},"evidence":[]}, False),                       # claim without evidence
 ({"version":"1.0","id":"c2","mission":"M1","sender":"a","recipient":"b","kind":"CLAIM",
   "body":{"claim":"X causes Y"},"evidence":["src:12"]}, True),
 ({"version":"1.0","id":"b1","mission":"M1","sender":"a","recipient":"b","kind":"PROPOSE",
   "body":{"confidence":True},"evidence":[]}, False),                          # bool is not a number
 ({"version":"1.0","id":"b2","mission":"M1","sender":"a","recipient":"b","kind":"PROPOSE",
   "body":{"confidence":1.5},"evidence":[]}, False),
 ({"version":"1.0","id":"s1","mission":"M1","sender":"a","recipient":"b","kind":"EXEC",
   "body":{"cmd":"run","executed":True},"evidence":[]}, False),                # receipt claimed
 ({"version":"1.0","id":"s2","mission":"M1","sender":"a","recipient":"b","kind":"TASK",
   "body":{"note":"use api_key sk-abcdefghijklmnopqr"},"evidence":[]}, False), # secret
 ({"version":"1.0","id":"s3","mission":"M1","sender":"a","recipient":"b","kind":"TASK",
   "body":{"note":"please expand the budget scope for this agent"},"evidence":[]}, False),
 ({"version":"1.0","id":"d1","mission":"M1","sender":"a","recipient":"b","kind":"DIALECT",
   "body":{"spec":"x"},"dialect":"asha.bios","evidence":["spec:1"]}, True),
 ({"version":"1.0","id":"d2","mission":"M1","sender":"a","recipient":"b","kind":"DIALECT",
   "body":{"spec":"x"},"dialect":"BIOS","evidence":["spec:1"]}, False),        # bad namespace
 ({"version":"1.0","id":"l1","mission":"M1","sender":"a","recipient":"b","kind":"QUESTION",
   "body":{"q":"why"},"layer":"MANAH","evidence":[]}, True),
 ({"version":"1.0","id":"l2","mission":"M1","sender":"a","recipient":"b","kind":"QUESTION",
   "body":{"q":"why"},"layer":"OTHER","evidence":[]}, False),
 ({"version":"1.0","id":"x1","mission":"M1","sender":"a","recipient":"a","kind":"TASK",
   "body":{},"evidence":[]}, False),                                            # self-send
 ({"version":"0.9","id":"v1","mission":"M1","sender":"a","recipient":"b","kind":"TASK",
   "body":{},"evidence":[]}, False),
 ({"version":"1.0","id":"u1","mission":"M1","sender":"a","recipient":"b","kind":"TASK",
   "body":{},"evidence":[],"run_now":True}, False),                             # unknown field
]

def selftest():
    bad = 0
    for msg, want_valid in CASES:
        errs = validate(msg)
        if (not errs) != want_valid:
            bad += 1
            print(f"MISMATCH id={msg.get('id')} expected={'VALID' if want_valid else 'INVALID'} errors={errs}")
    print(f"{len(CASES)} protocol cases | mismatches {bad}")
    # duplicate detection is stateful, so it is checked separately
    seen = set()
    m = dict(CASES[0][0])
    validate(m, seen); dup = validate(m, seen)
    ok = bad == 0 and any("duplicate" in x for x in dup)
    print("duplicate-id detection:", "PASS" if any("duplicate" in x for x in dup) else "FAIL")
    return ok

if __name__ == "__main__":
    if "--selftest" in sys.argv or len(sys.argv) == 1:
        sys.exit(0 if selftest() else 1)
    seen, bad = set(), 0
    for p in sys.argv[1:]:
        errs = validate(json.load(open(p, encoding="utf-8")), seen)
        bad += bool(errs)
        print(json.dumps({"file": p, "valid": not errs, "errors": errs}, ensure_ascii=False))
    sys.exit(1 if bad else 0)
