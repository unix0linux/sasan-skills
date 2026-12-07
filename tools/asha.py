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
# What a secret LOOKS like, by the shapes vendors actually issue -- not by the
# words people use to talk about secrets. The previous pattern was one regex
# of words plus two key prefixes, and on 2026-12-07 it let through the key
# formats this very project uses (sk-ant-..., sk-proj-... -- the hyphen after
# "sk-" broke its character class), every GitHub token but the classic one,
# AWS, Google, Slack, Stripe and JWT: 5 of 16 shapes. And it refused "a
# password manager is the right place for this" for containing a word.
# SECURITY-MANIFEST.md had marked "Secrets never travel in the bus" with a ✓.
SECRET_SHAPES = (
    ("an Anthropic or OpenAI key", r"(?<![A-Za-z0-9])sk-(?:ant-|proj-|svcacct-|admin-)?[A-Za-z0-9_-]{16,}"),
    ("a GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    ("an AWS access key id", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("a Google API key", r"\bAIza[0-9A-Za-z_-]{35}"),
    ("a Slack token", r"\bxox[abprs]-[0-9A-Za-z-]{10,}"),
    ("a Stripe secret key", r"\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{16,}"),
    ("a JSON Web Token", r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    ("a private key block", r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    ("a credential inside a URL", r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]{3,}@"),
    ("a bearer or basic credential", r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{16,}"),
    # A word is a secret only when a value is attached to it.
    ("a credential assigned a value", r"(?i)\b(?:api[_-]?key|access[_-]?key|secret[_-]?key|client[_-]?secret"
                                      r"|password|passwd|pwd|auth[_-]?token|token|private[_-]?key)"
                                      r"\b\s*[:=]\s*[\"']?[^\s\"',;]{6,}"),
)
_SHAPES = [(what, re.compile(p)) for what, p in SECRET_SHAPES]
SENSITIVE_FIELD = re.compile(r"(?i)^(?:api[_-]?key|access[_-]?key|secret|secret[_-]?key|client[_-]?secret"
                             r"|password|passwd|token|auth[_-]?token|private[_-]?key|authorization|bearer)$")


def secrets_in(value):
    """What KINDS of secret a message carries -- never the secret itself, so
    the error that reports one does not become the place it is stored."""
    found = []
    if isinstance(value, dict):
        for k, v in value.items():
            if SENSITIVE_FIELD.match(str(k)) and v not in (None, "", [], {}):
                found.append(f"a field named {k!r} carrying a value")
            found += secrets_in(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            found += secrets_in(v)
    elif isinstance(value, str):
        found += [what for what, rx in _SHAPES if rx.search(value)]
    return found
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
    kinds = secrets_in({k: v for k, v in m.items() if k != "version"})
    if kinds:
        e.append("possible secret in message (" + ", ".join(sorted(set(kinds)))
                 + "): secrets do not travel in the bus")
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

def _secret_cases():
    """Key-shaped values are built here at run time, never written whole into
    the repository: a file of realistic keys is exactly what a push guard
    should refuse, and the point is the shape, not the value."""
    f = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0"
    must = {
        "Anthropic key": "sk-" + "ant-api03-" + f,
        "OpenAI project key": "sk-" + "proj-" + f,
        "OpenAI classic key": "sk-" + f,
        "GitHub classic token": "ghp" + "_" + f,
        "GitHub fine-grained token": "github" + "_pat_11ABCDEFG0" + f + "_x" + f,
        "GitHub OAuth token": "gho" + "_" + f,
        "AWS access key id": "AKIA" + "IOSFODNN7EXAMPLE",
        "Google API key": "AIza" + "SyD" + f[:32],
        "Slack bot token": "xox" + "b-123456789012-" + f[:24],
        "Stripe secret key": "sk" + "_live_" + f[:24],
        "JWT": "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxIn0abc" + ".c2lnbmF0dXJlc2ln",
        "OpenSSH private key": "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
        "password assigned in text": "the config has password=" + f[:12],
        "token assigned in text": "token: " + f[:20],
        "Bearer header": "Authorization: Bearer " + f,
        "credential in a URL": "https://admin:" + f[:10] + "@example.org/x",
    }
    must_not = [
        "the answer used 900 tokens",
        "count the token budget before the run",
        "a password manager is the right place for this",
        "the secret of the method is replication",
        "the api key goes in the environment, never in an argument",
        "Since OpenSSH 8.8 ssh-rsa signatures are disabled",
        "mission " + "deskseed0000000000000000000000ff",
        "sha256 " + "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        "uuid " + "123e4567-e89b-12d3-a456-426614174000",
        "the task-scheduler handles sk-style naming",
        "رمز عبور را در محیط نگه دار، نه در پیام",
        # Four more from an independent measurement by Claude (cloud) on main,
        # which found 6/11 of its own ordinary sentences blocked by the old
        # filter -- a second list is the better test of a filter than the first.
        "rotate your api_key policy quarterly",
        "set the authorization model before shipping",
        "bearer of good news",
        "no secret here at all",
    ]
    return must, must_not


def selftest():
    must, must_not = _secret_cases()
    base = {"version": "1.0", "id": "k1", "mission": "M1", "sender": "a",
            "recipient": "b", "kind": "PROPOSE", "evidence": []}
    flagged = lambda body: any("secret" in x for x in validate(dict(base, body=body)))
    missed = [k for k, v in must.items() if not flagged({"note": v})]
    false = [t for t in must_not if flagged({"note": t})]
    field = flagged({"api_key": "plain-value-123456"})
    empty_field = flagged({"api_key": ""})
    leaks = [k for k, v in must.items()
             if any(v in x for x in validate(dict(base, body={"note": v})))]
    print(f"secret shapes caught: {len(must) - len(missed)}/{len(must)}"
          + (f"  MISSED: {missed}" if missed else ""))
    print(f"ordinary text left alone: {len(must_not) - len(false)}/{len(must_not)}"
          + (f"  FLAGGED: {false}" if false else ""))
    print("a field named api_key carrying a value:", "PASS" if field else "FAIL")
    print("an empty api_key field is not a secret:", "PASS" if not empty_field else "FAIL")
    print("no error message repeats the secret it found:", "PASS" if not leaks else f"FAIL {leaks}")
    secrets_ok = not missed and not false and field and not empty_field and not leaks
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
    ok = bad == 0 and any("duplicate" in x for x in dup) and secrets_ok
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
