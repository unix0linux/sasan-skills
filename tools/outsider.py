#!/usr/bin/env python3
"""outsider.py — bring a model from another vendor in as an adversarial reviewer.

The sharpest criticism this project has received is that its rigour is
self-graded: `bench.py` scores changes written by the same author, against cases
chosen by the same author, with a verdict read by the same author. A skeptic
cannot check it, and the collection's whole premise is that claims must survive
a check someone else can run. "Someone else" has so far meant another session of
the same model.

This tool makes it mean a different model. It sends a claim from this repository
to an outside vendor and asks that model to falsify it — not to review it
kindly, to break it. The exchange is logged in full so the challenge, the
answer and the model that gave it can be read back later by anyone.

    export OPENAI_API_KEY=...            # never passed as an argument
    python3 -I tools/outsider.py models
    python3 -I tools/outsider.py challenge \\
        --claim "The live ISO boots to a login prompt" \\
        --evidence tools/liveiso/LIVE-BUILD-DEFECTS.md
    python3 -I tools/outsider.py ask --prompt "..." --dry-run
    python3 -I tools/outsider.py log

**On the key.** It is read from the environment and nowhere else. It is never
accepted as a command-line argument (arguments land in shell history and in
process listings), never written to the log, and never printed — not in an
error message, not in --dry-run output. If you are about to paste a key into a
chat window or a file in this repository, don't.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "tools", "outsider", "exchanges.db")

# One table per vendor. Each needs an OpenAI-compatible chat endpoint, which
# most of them now expose, so a base URL and an env var name is the whole
# adapter. Adding a vendor is a row here, not a new client.
# Four paid vendors and one free path.
#
# `local` is the one that costs nothing. Ollama, llama.cpp's server, vLLM,
# LM Studio and text-generation-webui all speak the OpenAI chat-completions
# shape, so a base URL and an env var name is the whole adapter — this file
# said exactly that in a comment for weeks while providing no way to set
# either, and an audit called it out: every bridge here required a paid cloud
# account, while skills/ai-model-negotiator advertised running open-weight
# models locally and nothing in tools/ implemented it.
#
#   ollama serve && ollama pull qwen3:8b
#   python3 -I tools/outsider.py ask --vendor local --model qwen3:8b --prompt ...
#
# ZAL_LOCAL_BASE moves it (default http://127.0.0.1:11434/v1). Most local
# servers want no key at all, so `local` has no env var and sends no
# Authorization header; set ZAL_LOCAL_KEY only if yours demands one.
#
# `custom` is the escape hatch for any other OpenAI-compatible endpoint —
# a colleague's server, a cheaper provider, a gateway — via ZAL_CUSTOM_BASE
# and ZAL_CUSTOM_KEY. A key still comes from the environment and never from
# an argument, as everywhere else here.
VENDORS = {
    "openai":   {"env": "OPENAI_API_KEY",   "base": "https://api.openai.com/v1",
                 "default_model": "gpt-5.1"},
    "deepseek": {"env": "DEEPSEEK_API_KEY", "base": "https://api.deepseek.com/v1",
                 "default_model": "deepseek-chat"},
    "xai":      {"env": "XAI_API_KEY",      "base": "https://api.x.ai/v1",
                 "default_model": "grok-4"},
    "mistral":  {"env": "MISTRAL_API_KEY",  "base": "https://api.mistral.ai/v1",
                 "default_model": "mistral-large-latest"},
    "local":    {"env": "ZAL_LOCAL_KEY",    "optional_key": True,
                 "base": os.environ.get("ZAL_LOCAL_BASE",
                                        "http://127.0.0.1:11434/v1"),
                 "default_model": os.environ.get("ZAL_LOCAL_MODEL", "qwen3:8b")},
    "custom":   {"env": "ZAL_CUSTOM_KEY",   "optional_key": True,
                 "base": os.environ.get("ZAL_CUSTOM_BASE", ""),
                 "default_model": os.environ.get("ZAL_CUSTOM_MODEL", "default")},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS exchanges(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL, vendor TEXT NOT NULL, model TEXT NOT NULL,
    kind TEXT NOT NULL, claim TEXT, prompt TEXT NOT NULL,
    answer TEXT, error TEXT, tokens INTEGER);
"""

CHALLENGE_SYSTEM = (
    "You are reviewing a claim made by a software project that says it never "
    "asserts anything without a check someone else can run. Your job is to "
    "falsify the claim, not to praise it or to balance criticism with merit.\n"
    "Answer in four labelled parts, and keep each one short:\n"
    "1. WHAT THE CLAIM WOULD REQUIRE to be true — the conditions, stated plainly.\n"
    "2. WHAT THE EVIDENCE ACTUALLY SHOWS — quote the evidence given, and say "
    "where it falls short of part 1.\n"
    "3. THE STRONGEST ATTACK — the single most likely way this claim is wrong "
    "or overstated, with the reasoning.\n"
    "4. WHAT WOULD SETTLE IT — one concrete test whose result would decide the "
    "question either way.\n"
    "If you cannot find a real weakness, say exactly that in part 3 rather than "
    "inventing one. A manufactured objection is worse than none."
)


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    return c


def key_for(vendor: str) -> str | None:
    """The key comes from the environment. There is no other path on purpose."""
    return os.environ.get(VENDORS[vendor]["env"]) or None


# A vendor's own error text can carry a partially masked key - OpenAI's 401
# echoes `sk-not-a************0000`, which still discloses the first eight and
# last four characters. Removing only the exact key is not enough, so anything
# key-shaped is removed too.
#
# An audit defeated the first version of this five ways, each reproduced:
#   * a masked value with NO vendor prefix ("FAKEMISTRAL0000...") matched
#     nothing, and a mask cannot be exact-matched against the real key either;
#   * "." and "•" as mask characters fell outside the character class, so the
#     match died after three characters and the prefix AND suffix survived -
#     exactly the disclosure the paragraph above says it defends against;
#   * a key of eight characters or fewer was never exact-matched, because of a
#     `len(k) > 8` test meant to avoid redacting short words;
#   * a newline inside the token split it, and only the first half went.
# The patterns below are built from the masks and separators actually seen
# rather than from one vendor's format, and the exact-key pass now also
# tolerates whitespace inside the token.
_MASK = r"[A-Za-z0-9*_.\u2022\u00b7\u25cf\u2219x\-]"
KEYLIKE = re.compile(
    # with a known vendor prefix: short tails allowed, since "sk-FAK...1111"
    # is itself a disclosure
    r"\b(?:sk|xai|ds|mist|gsk|pplx|api)[-_]" + _MASK + r"{3,}"
    # or any long opaque run that contains a mask character: a masked secret
    r"|\b(?=[A-Za-z0-9]*[*.\u2022\u00b7\u25cf])" + _MASK + r"{12,}"
    # or a bearer/api-key label followed by anything token-shaped
    # the label is captured so the error stays readable: only the token goes
    r"|((?:bearer|api[-_ ]?key|x-api-key|authorization)\s*[:=]?\s*)"
    r"(?=" + _MASK + r"*[0-9*.\u2022\u00b7\u25cf]|[A-Za-z0-9]{16,})" + _MASK + r"{6,}",
    re.I)


def redact(text: str) -> str:
    """No key, and no partially masked key, reaches the log or the terminal.

    Short keys are redacted too. The earlier `len(k) > 8` guard was there to
    stop a one-letter variable from blanking the whole file; the length floor
    is now 4, which is short enough for any real credential and long enough
    not to match a word by accident.
    """
    out = text
    for v in VENDORS.values():
        k = os.environ.get(v["env"])
        if not k or len(k) < 4:
            continue
        # Length alone is the wrong discriminator, and the first attempt at
        # this proved it twice. A floor of 9 let an 8-character key through;
        # a floor of 4 then blanked the word "short" out of ordinary prose,
        # which an existing self-test caught. CONTEXT is the discriminator:
        #   8 characters or more  -> a value that long is not a word; remove
        #                            it wherever it appears.
        #   4 to 7 characters     -> remove it only where it is presented AS a
        #                            credential, after bearer/key/token and
        #                            friends. Short enough to be a real word,
        #                            and a real word in prose is not a leak.
        pat = r"[\s]*".join(re.escape(c) for c in k)   # tolerate a wrapped line
        if len(k) >= 8:
            out = re.sub(pat, "<redacted>", out)
        else:
            out = re.sub(r"(?i)((?:bearer|api[-_ ]?key|x-api-key|authorization|"
                         r"token|secret)\s*[:=]?\s*)" + pat,
                         lambda m: m.group(1) + "<redacted>", out)
    return KEYLIKE.sub(lambda m: (m.group(1) or "") + "<redacted>", out)


def call(vendor: str, model: str, system: str, user: str,
         timeout: int = 180) -> dict:
    spec = VENDORS[vendor]
    k = key_for(vendor)
    # A local server usually wants no key. Requiring one here was the whole
    # reason the free path did not exist: the adapter was three lines away and
    # the gate in front of it refused anything without a credential.
    if not k and not spec.get("optional_key"):
        return {"error": f"no key: set {spec['env']} in the environment "
                         f"(not as an argument, not in a file in this repo)"}
    if not spec.get("base"):
        return {"error": f"no endpoint: set ZAL_{vendor.upper()}_BASE to an "
                         f"OpenAI-compatible URL"}
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }).encode()
    req = urllib.request.Request(
        f"{spec['base']}/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {k}"} if k else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode()[:300]
        except Exception:
            pass
        return {"error": redact(f"HTTP {e.code}: {detail or e.reason}")}
    except Exception as e:  # network, timeout, bad JSON
        return {"error": redact(f"{type(e).__name__}: {e}")}
    try:
        text = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        return {"error": "the vendor returned no message content"}
    return {"answer": text,
            "tokens": (payload.get("usage") or {}).get("total_tokens")}


def record(vendor, model, kind, claim, prompt, res) -> int:
    c = db()
    rid = c.execute(
        "INSERT INTO exchanges(at,vendor,model,kind,claim,prompt,answer,error,tokens)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (now(), vendor, model, kind, claim, redact(prompt),
         res.get("answer"), res.get("error"), res.get("tokens"))).lastrowid
    c.commit()
    c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return rid


def cmd_models(a) -> int:
    print(f"{'vendor':<10}{'env var':<20}{'key present':<13}default model")
    for name, spec in VENDORS.items():
        print(f"{name:<10}{spec['env']:<20}"
              f"{('yes' if key_for(name) else 'no'):<13}{spec['default_model']}")
    print("\nSet the key in the environment only. Never as an argument, never in a file here.")
    return 0


def cmd_ask(a) -> int:
    model = a.model or VENDORS[a.vendor]["default_model"]
    system = "Answer precisely. If you do not know, say so rather than guessing."
    if a.dry_run:
        print(f"vendor={a.vendor} model={model} key={'set' if key_for(a.vendor) else 'MISSING'}")
        print(f"system: {system}\nuser: {a.prompt[:600]}")
        return 0
    res = call(a.vendor, model, system, a.prompt)
    rid = record(a.vendor, model, "ask", None, a.prompt, res)
    if "error" in res:
        print(f"[{rid}] {res['error']}", file=sys.stderr)
        return 1
    print(res["answer"])
    print(f"\n-- logged as exchange {rid} ({a.vendor}/{model}, "
          f"{res.get('tokens') or '?'} tokens)")
    return 0


def cmd_challenge(a) -> int:
    model = a.model or VENDORS[a.vendor]["default_model"]
    evidence = ""
    if a.evidence:
        path = a.evidence if os.path.isabs(a.evidence) else os.path.join(ROOT, a.evidence)
        if not os.path.exists(path):
            print(f"no such evidence file: {a.evidence}", file=sys.stderr)
            return 2
        with open(path, encoding="utf-8") as fh:
            evidence = fh.read()[:a.max_evidence]
    user = (f"CLAIM:\n{a.claim}\n\n"
            + (f"EVIDENCE THE PROJECT OFFERS (from {a.evidence}, "
               f"truncated to {a.max_evidence} characters):\n{evidence}\n"
               if evidence else "The project offers no evidence file for this claim.\n"))
    if a.dry_run:
        print(f"vendor={a.vendor} model={model} key={'set' if key_for(a.vendor) else 'MISSING'}")
        print(f"evidence: {len(evidence)} chars\n--- user message ---\n{user[:900]}")
        return 0
    res = call(a.vendor, model, CHALLENGE_SYSTEM, user)
    rid = record(a.vendor, model, "challenge", a.claim, user, res)
    if "error" in res:
        print(f"[{rid}] {res['error']}", file=sys.stderr)
        return 1
    print(f"=== {a.vendor}/{model} on: {a.claim}\n")
    print(res["answer"])
    print(f"\n-- logged as exchange {rid} ({res.get('tokens') or '?'} tokens)")
    return 0


DEBATE_SYSTEM = (
    "You are one of two models arguing a technical question to resolution. The "
    "other is Claude, which wrote the project under discussion and is therefore "
    "the party with something to defend.\n"
    "Read the whole transcript. Reply ONLY with your next turn: no preamble, no "
    "summary of what was already said.\n"
    "Rules you are held to:\n"
    "- Concede a point the moment it is established. An argument that never "
    "concedes anything is not an argument.\n"
    "- Attack the strongest version of the other side, never a weakened one.\n"
    "- Name the evidence that would settle each disagreement, and say which "
    "side it would favour before anyone runs it.\n"
    "- If you are now in agreement, say so and state the conclusion you both "
    "reached. Do not manufacture a remaining dispute to keep the exchange going."
)


def transcript_path(name: str) -> str:
    return os.path.join(ROOT, "tools", "outsider", f"debate-{name}.md")


def cmd_debate(a) -> int:
    path = transcript_path(a.name)
    os.makedirs(os.path.dirname(path), exist_ok=True)

    if a.action == "init":
        if os.path.exists(path) and not a.force:
            print(f"{path} exists; --force to restart it")
            return 2
        if not a.topic:
            print("init needs --topic", file=sys.stderr)
            return 2
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"# Debate: {a.topic}\n\nStarted {now()}. "
                     f"Claude and an outside model argue this to resolution.\n"
                     f"Each turn is appended; nothing is rewritten.\n")
        print(f"created {os.path.relpath(path, ROOT)}")
        print("add Claude's opening turn with:  debate --action say --text '...'")
        return 0

    if not os.path.exists(path):
        print(f"no debate named {a.name}; run --action init first", file=sys.stderr)
        return 2
    body = open(path, encoding="utf-8").read()

    if a.action == "say":
        if not a.text:
            print("say needs --text", file=sys.stderr)
            return 2
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"\n\n## Claude · {now()}\n\n{a.text}\n")
        print(f"appended Claude's turn to {os.path.relpath(path, ROOT)}")
        return 0

    if a.action == "show":
        print(body)
        return 0

    # action == send: hand the whole transcript to the outside model
    if "## Claude" not in body:
        print("nothing to answer yet — add Claude's turn first", file=sys.stderr)
        return 2
    model = a.model or VENDORS[a.vendor]["default_model"]
    if a.dry_run:
        print(f"vendor={a.vendor} model={model} "
              f"key={'set' if key_for(a.vendor) else 'MISSING'}")
        print(f"transcript: {len(body)} chars, "
              f"{body.count('## Claude')} Claude turn(s), "
              f"{body.count('## ' + a.vendor)} reply(ies)")
        return 0
    res = call(a.vendor, model, DEBATE_SYSTEM, body)
    record(a.vendor, model, "debate", a.name, body[-4000:], res)
    if "error" in res:
        print(res["error"], file=sys.stderr)
        return 1
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"\n\n## {a.vendor}/{model} · {now()}\n\n{res['answer']}\n")
    print(res["answer"])
    print(f"\n-- appended to {os.path.relpath(path, ROOT)} "
          f"({res.get('tokens') or '?'} tokens). Send that file back to Claude "
          f"for the next turn.")
    return 0


def cmd_log(a) -> int:
    c = db()
    rows = c.execute("SELECT id,at,vendor,model,kind,claim,error,tokens FROM "
                     "exchanges ORDER BY id DESC LIMIT ?", (a.limit,)).fetchall()
    if not rows:
        print("no exchanges recorded yet")
        return 0
    for rid, at, vendor, model, kind, claim, err, tok in rows:
        head = f"{rid:>4}  {at}  {vendor}/{model}  {kind}"
        print(head + (f"  [{tok} tokens]" if tok else ""))
        if claim:
            print(f"      claim: {claim[:100]}")
        if err:
            print(f"      ERROR: {err[:120]}")
    return 0


def cmd_show(a) -> int:
    row = db().execute("SELECT vendor,model,kind,claim,answer,error FROM exchanges "
                       "WHERE id=?", (a.id,)).fetchone()
    if not row:
        print(f"no exchange {a.id}", file=sys.stderr)
        return 2
    vendor, model, kind, claim, answer, err = row
    print(f"{vendor}/{model} · {kind}" + (f"\nclaim: {claim}" if claim else ""))
    print()
    print(answer or f"ERROR: {err}")
    return 0


def selftest() -> int:
    fails = []

    def check(name, cond):
        print(("  PASS  " if cond else "  FAIL  ") + name)
        if not cond:
            fails.append(name)

    # Redaction is the safety-critical part, so it is what gets attacked.
    os.environ["OPENAI_API_KEY"] = "sk-test-SECRETVALUE-123456"
    check("a key in a message is redacted",
          "SECRETVALUE" not in redact("Bearer sk-test-SECRETVALUE-123456 failed"))
    check("redaction leaves other text intact",
          redact("plain text") == "plain text")
    os.environ["OPENAI_API_KEY"] = "short"
    check("a implausibly short value is not used to redact everything",
          redact("a short story") == "a short story")
    # the vendor's own 401 leaks a partially masked key; that must go too
    leaked = 'Incorrect API key provided: sk-not-a************0000. See docs.'
    check("a vendor's partially masked key is also removed",
          "sk-not-a" not in redact(leaked) and "0000." not in redact(leaked))
    check("removing a masked key leaves the rest of the message readable",
          "Incorrect API key provided" in redact(leaked) and "See docs." in redact(leaked))
    del os.environ["OPENAI_API_KEY"]
    check("no key means no key", key_for("openai") is None)
    r = call("openai", "x", "s", "u")
    check("a missing key is an error, not a crash", "error" in r and "no key" in r["error"])
    check("the error names the env var, not a flag", "OPENAI_API_KEY" in r["error"])

    # `custom` has no endpoint until someone sets ZAL_CUSTOM_BASE, which is
    # the point of it, so the old blanket assertion is split rather than
    # loosened: a PAID vendor must be complete, and an optional-key vendor
    # must still name its variables and fail cleanly when unconfigured.
    paid = {k: v for k, v in VENDORS.items() if not v.get("optional_key")}
    check(f"every paid vendor has an endpoint, an env var and a model "
          f"({len(paid)} of them)",
          len(paid) >= 4 and all(v.get("base") and v.get("env")
                                 and v.get("default_model")
                                 for v in paid.values()))
    check("every vendor names an env var and a default model, paid or not",
          all(v.get("env") and v.get("default_model") for v in VENDORS.values()))
    check("the free local path has an endpoint out of the box",
          bool(VENDORS["local"]["base"]))
    # The free path must not become a silent no-op when it is misconfigured.
    import os as _os
    _keep = VENDORS["custom"]["base"]
    VENDORS["custom"]["base"] = ""
    r2 = call("custom", "m", "s", "u")
    VENDORS["custom"]["base"] = _keep
    check("an unconfigured endpoint is an error that names the variable",
          "error" in r2 and "ZAL_CUSTOM_BASE" in r2["error"])
    check("a keyless vendor is not refused for having no key",
          "no key" not in r2.get("error", ""))
    check("the challenge prompt forbids inventing an objection",
          "rather than inventing one" in CHALLENGE_SYSTEM)

    import tempfile
    global DB
    keep = DB
    with tempfile.TemporaryDirectory() as td:
        DB = os.path.join(td, "e.db")
        rid = record("openai", "m", "ask", None, "p", {"error": "boom"})
        check("an error is recorded, not swallowed", rid == 1)
        got = db().execute("SELECT error,answer FROM exchanges WHERE id=1").fetchone()
        check("a failed exchange is stored with no answer",
              got[0] == "boom" and got[1] is None)
    DB = keep

    check("the debate prompt requires conceding a settled point",
          "Concede a point the moment it is established" in DEBATE_SYSTEM)
    check("the debate prompt forbids manufacturing a dispute",
          "Do not manufacture a remaining dispute" in DEBATE_SYSTEM)

    import types
    keep_root = globals()["ROOT"]
    with tempfile.TemporaryDirectory() as td:
        globals()["ROOT"] = td
        A = types.SimpleNamespace
        rc = cmd_debate(A(action="init", name="t", topic="x", force=False,
                          text=None, vendor="openai", model=None, dry_run=False))
        check("init creates a transcript", rc == 0 and os.path.exists(transcript_path("t")))
        rc = cmd_debate(A(action="init", name="t", topic="x", force=False,
                          text=None, vendor="openai", model=None, dry_run=False))
        check("init refuses to overwrite a running debate", rc == 2)
        rc = cmd_debate(A(action="send", name="t", topic=None, text=None,
                          force=False, vendor="openai", model=None, dry_run=True))
        check("send refuses when Claude has not spoken yet", rc == 2)
        rc = cmd_debate(A(action="say", name="t", topic=None, text="opening",
                          force=False, vendor="openai", model=None, dry_run=False))
        body = open(transcript_path("t"), encoding="utf-8").read()
        check("a turn is appended, not overwritten",
              rc == 0 and "opening" in body and "# Debate: x" in body)
        rc = cmd_debate(A(action="send", name="t", topic=None, text=None,
                          force=False, vendor="openai", model=None, dry_run=True))
        check("send is ready once a turn exists", rc == 0)
    globals()["ROOT"] = keep_root

    print()
    if fails:
        print(f"{len(fails)} failed")
        return 1
    print("all outsider self-tests passed")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vendor", choices=sorted(VENDORS), default="openai")
    ap.add_argument("--model")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("models", help="which vendors are configured and keyed").set_defaults(fn=cmd_models)

    p = sub.add_parser("ask", help="one question, logged")
    p.add_argument("--prompt", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_ask)

    p = sub.add_parser("challenge", help="ask an outside model to falsify a claim")
    p.add_argument("--claim", required=True)
    p.add_argument("--evidence", help="a file in this repo to send as the evidence")
    p.add_argument("--max-evidence", type=int, default=12000)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_challenge)

    p = sub.add_parser("debate", help="a running argument between Claude and an outside model")
    p.add_argument("--action", choices=["init", "say", "send", "show"], required=True)
    p.add_argument("--name", default="main")
    p.add_argument("--topic"); p.add_argument("--text")
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_debate)

    p = sub.add_parser("log"); p.add_argument("--limit", type=int, default=20)
    p.set_defaults(fn=cmd_log)
    p = sub.add_parser("show"); p.add_argument("id", type=int); p.set_defaults(fn=cmd_show)
    sub.add_parser("selftest").set_defaults(fn=lambda a: selftest())

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
