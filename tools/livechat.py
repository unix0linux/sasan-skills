#!/usr/bin/env python3
"""livechat.py — two models arguing continuously, on your machine, until you stop it.

`outsider.py debate` needed a person between every turn: Claude wrote, you ran
a command, the other model answered, you carried it back. That is not a
conversation, it is a courier service.

This runs both sides itself. It calls Anthropic for Claude's turn and another
vendor for the other side, appends each turn to a transcript on disk, and keeps
going until one of four things stops it:

  * you press Ctrl-C, or `touch` the stop file;
  * the turn budget runs out (there is always one);
  * both sides say they have converged, in the agreed word;
  * a vendor call fails twice in a row.

**It spends money while it runs.** Two paid APIs, one call each per round, for
as long as it is running. That is why `--max-turns` has no "unlimited" value
and why the cost estimate prints before the first call. An argument left
running overnight is an argument you are paying for overnight.

**Keys come from the environment and nowhere else** — never an argument, never
a file, never printed. Key-shaped text is stripped from everything written to
disk, including a vendor's own error messages, which can echo a masked key.

    export ANTHROPIC_API_KEY=...        # read -rs keeps it out of shell history
    export OPENAI_API_KEY=...
    python3 -I tools/livechat.py start \\
        --topic "Does the live-ISO evidence support what the project claims?" \\
        --opening "$(cat tools/outsider/debate-iso.md)" \\
        --max-turns 20
    touch tools/livechat/STOP          # stops it after the turn in flight
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import signal
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.join(ROOT, "tools", "livechat")
STOP = os.path.join(HOME, "STOP")

CONVERGED = "WE HAVE CONVERGED"

SIDES = {
    "claude": {
        "env": "ANTHROPIC_API_KEY",
        "url": "https://api.anthropic.com/v1/messages",
        "model": "claude-opus-4-20250514",
        "kind": "anthropic",
    },
    "openai": {
        "env": "OPENAI_API_KEY",
        "url": "https://api.openai.com/v1/chat/completions",
        "model": "gpt-5.1",
        "kind": "openai",
    },
}

SYSTEM = (
    "You are one of two models arguing a technical question to resolution. The "
    "transcript of the whole exchange is given to you each turn; reply with "
    "your next turn only, no preamble and no summary of what was already said.\n"
    "You are held to five things:\n"
    "1. Concede a point the moment it is established, and say which part of "
    "your own position fell. An argument that never concedes is not an argument.\n"
    "2. Attack the strongest version of the other side, never a weakened one.\n"
    "3. Every claim about code or data carries what would check it: a command, "
    "a file and a line, or a URL. Say plainly when you are reasoning without "
    "evidence.\n"
    "4. Name the observation that would change your mind, at the end of every "
    "turn.\n"
    f"5. When the disagreement is settled, write {CONVERGED} on its own line "
    "followed by the conclusion you both reached, and stop. Do not manufacture "
    "a remaining dispute to keep the exchange alive. Ending early is a success, "
    "not a failure.\n"
    "Keep each turn under roughly 400 words. Length is not force."
)

KEYLIKE = re.compile(r"\b(?:sk|xai|ds|mist|ant)[-_][A-Za-z0-9*_\-]{6,}", re.I)


def redact(text: str) -> str:
    out = text
    for spec in SIDES.values():
        k = os.environ.get(spec["env"])
        if k and len(k) > 8:
            out = out.replace(k, "<redacted>")
    return KEYLIKE.sub("<redacted>", out)


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def key_for(side: str) -> str | None:
    return os.environ.get(SIDES[side]["env"]) or None


def call(side: str, model: str, transcript: str, timeout: int = 240) -> dict:
    spec = SIDES[side]
    k = key_for(side)
    if not k:
        return {"error": f"no key: set {spec['env']} in the environment"}

    if spec["kind"] == "anthropic":
        body = {"model": model, "max_tokens": 1200, "system": SYSTEM,
                "messages": [{"role": "user", "content": transcript}]}
        headers = {"content-type": "application/json", "x-api-key": k,
                   "anthropic-version": "2023-06-01"}
    else:
        body = {"model": model,
                "messages": [{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": transcript}]}
        headers = {"content-type": "application/json", "authorization": f"Bearer {k}"}

    req = urllib.request.Request(spec["url"], data=json.dumps(body).encode(),
                                 headers=headers)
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
    except Exception as e:
        return {"error": redact(f"{type(e).__name__}: {e}")}

    try:
        if spec["kind"] == "anthropic":
            text = "".join(b.get("text", "") for b in payload.get("content", []))
            usage = payload.get("usage") or {}
            tok = (usage.get("input_tokens", 0) or 0) + (usage.get("output_tokens", 0) or 0)
        else:
            text = payload["choices"][0]["message"]["content"]
            tok = (payload.get("usage") or {}).get("total_tokens")
    except (KeyError, IndexError):
        return {"error": "the vendor returned no message content"}
    if not text.strip():
        return {"error": "the vendor returned an empty turn"}
    return {"answer": text, "tokens": tok}


def append(path: str, who: str, model: str, text: str) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"\n\n## {who} · {model} · {now()}\n\n{redact(text)}\n")


def cmd_start(a) -> int:
    os.makedirs(HOME, exist_ok=True)
    path = os.path.join(HOME, f"chat-{a.name}.md")

    missing = [s for s in SIDES if not key_for(s)]
    if missing and not a.dry_run:
        for s in missing:
            print(f"missing {SIDES[s]['env']} for side '{s}'", file=sys.stderr)
        print("\nSet them in the environment, not as arguments:\n"
              "  read -rs ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY",
              file=sys.stderr)
        return 2

    if os.path.exists(STOP):
        os.remove(STOP)
        print(f"removed a leftover {os.path.relpath(STOP, ROOT)}")

    if not os.path.exists(path):
        if not a.topic:
            print("a new chat needs --topic", file=sys.stderr)
            return 2
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"# {redact(a.topic)}\n\nStarted {now()}. Two models, "
                     f"alternating, until stopped. Nothing here is rewritten.\n")
        if a.opening:
            append(path, "claude", SIDES["claude"]["model"], a.opening)
            print("opening turn written")
    else:
        print(f"continuing {os.path.relpath(path, ROOT)}")

    print(f"\nup to {a.max_turns} turns, roughly "
          f"{a.max_turns // 2} rounds. Stop it with Ctrl-C or:\n"
          f"  touch {os.path.relpath(STOP, ROOT)}\n"
          f"Each turn is one paid API call. This costs money for as long as it runs.\n")

    stopping = {"now": False}

    def on_sig(_signum, _frame):
        stopping["now"] = True
        print("\n-- stopping after the turn in flight", file=sys.stderr)

    signal.signal(signal.SIGINT, on_sig)
    signal.signal(signal.SIGTERM, on_sig)

    body = open(path, encoding="utf-8").read()
    # whoever did not speak last, speaks next
    order = ["claude", "openai"]
    last = None
    for s in order:
        tag = f"## {s} ·"
        if tag in body:
            idx = body.rfind(tag)
            if last is None or idx > last[1]:
                last = (s, idx)
    nxt = order[(order.index(last[0]) + 1) % 2] if last else "claude"

    # `turns` counts transcript turns; `billed` counts requests the vendor
    # served and therefore charged for. They used to be the same variable, and
    # the error path did `fails += 1; continue` WITHOUT incrementing it, so a
    # request answered with HTTP 200 and an empty text block was free as far
    # as the budget was concerned. Measured against a counting transport: 8
    # paid calls under `--max-turns 4`, exit 0 — exactly 2x, because a reject
    # followed by a success resets `fails`. The money guard was enforced in
    # the wrong unit. `--max-turns` now bounds the paid calls, which is what
    # the docstring promises and what the user's bill is denominated in.
    turns = fails = billed = 0
    while billed < a.max_turns:
        if stopping["now"] or os.path.exists(STOP):
            print(f"\nstopped by {'signal' if stopping['now'] else 'the stop file'} "
                  f"after {turns} turn(s)")
            break
        model = SIDES[nxt]["model"]
        if a.dry_run:
            print(f"[dry run] turn {turns + 1}: {nxt}/{model}, "
                  f"transcript {len(body)} chars, "
                  f"key {'set' if key_for(nxt) else 'MISSING'}")
            turns += 1; billed += 1
            nxt = order[(order.index(nxt) + 1) % 2]
            # honour the pause here too: without it a dry run races through the
            # whole budget in under a second and the stop path is untestable,
            # which is how a broken stop would have shipped.
            time.sleep(a.pause)
            continue

        print(f"-- call {billed + 1}/{a.max_turns} (turn {turns + 1}): "
              f"{nxt} thinking...", flush=True)
        res = call(nxt, model, body)
        billed += 1 if "no key" not in str(res.get("error", "")) else 0
        if "error" in res:
            fails += 1
            print(f"   ! {res['error'][:160]}", file=sys.stderr)
            if fails >= 2:
                print("two failures in a row; stopping rather than looping on an error",
                      file=sys.stderr)
                return 1
            time.sleep(5)
            continue
        fails = 0
        append(path, nxt, model, res["answer"])
        body = open(path, encoding="utf-8").read()
        turns += 1
        # redact() on the way to the terminal too. The disk write at append()
        # had it and this line did not, so one run showed the same string
        # redacted in the transcript and verbatim on screen.
        head = redact(res["answer"]).strip().split("\n")[0][:110]
        print(f"   {head}  [{res.get('tokens') or '?'} tokens]")

        if CONVERGED in res["answer"]:
            print(f"\nboth sides converged after {turns} turn(s). "
                  f"That is the design working, not a fault.")
            break
        nxt = order[(order.index(nxt) + 1) % 2]
        time.sleep(a.pause)

    if turns >= a.max_turns:
        print(f"\nturn budget of {a.max_turns} spent. Raise --max-turns and run "
              f"`start` again to continue the same transcript.")
    print(f"transcript: {os.path.relpath(path, ROOT)}")
    return 0


def cmd_show(a) -> int:
    path = os.path.join(HOME, f"chat-{a.name}.md")
    if not os.path.exists(path):
        print(f"no chat named {a.name}", file=sys.stderr)
        return 2
    print(open(path, encoding="utf-8").read())
    return 0


def cmd_status(a) -> int:
    print(f"{'side':<9}{'env var':<22}{'key':<7}model")
    for s, spec in SIDES.items():
        print(f"{s:<9}{spec['env']:<22}"
              f"{('yes' if key_for(s) else 'no'):<7}{spec['model']}")
    if os.path.isdir(HOME):
        chats = [f for f in sorted(os.listdir(HOME)) if f.startswith("chat-")]
        print(f"\ntranscripts: {', '.join(chats) if chats else 'none yet'}")
    print(f"stop file {'EXISTS — a run would stop at once' if os.path.exists(STOP) else 'not present'}")
    return 0


def selftest() -> int:
    fails = []

    def check(name, cond):
        print(("  PASS  " if cond else "  FAIL  ") + name)
        if not cond:
            fails.append(name)

    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-SECRETVALUE-123456"
    check("a key is redacted from anything written",
          "SECRETVALUE" not in redact("Bearer sk-ant-SECRETVALUE-123456 failed"))
    leaked = "Incorrect API key provided: sk-ant-***************6789. See docs."
    check("a vendor's partially masked key is redacted too",
          "sk-ant-" not in redact(leaked))
    check("redaction leaves the readable part of the error",
          "Incorrect API key provided" in redact(leaked))
    del os.environ["ANTHROPIC_API_KEY"]

    check("no key means an error, not a crash",
          "error" in call("claude", "m", "t") and
          "ANTHROPIC_API_KEY" in call("claude", "m", "t")["error"])
    check("the error names the env var, never a flag",
          "--key" not in call("claude", "m", "t")["error"])

    check("both sides are configured", set(SIDES) == {"claude", "openai"})
    check("the system prompt requires conceding",
          "Concede a point the moment it is established" in SYSTEM)
    check("the system prompt forbids manufacturing a dispute",
          "Do not manufacture a remaining dispute" in SYSTEM)
    check("ending early is named a success, not a failure",
          "Ending early is a success" in SYSTEM)
    check("there is an agreed word for convergence",
          CONVERGED in SYSTEM and len(CONVERGED) > 5)

    # The budget is the money guard, and a mutation test found it was the one
    # thing in this file no test protected: replacing `turns < a.max_turns`
    # with an unbounded loop survived the whole suite.
    #
    # The exits, RUN rather than read. Until 2026-12-07 every exit path was
    # checked as a string in inspect.getsource(cmd_start): a review disabled
    # the stop entirely -- `if False and (stopping["now"] or
    # os.path.exists(STOP)):` -- and "all livechat self-tests passed", because
    # the words were still there. Neither the stop file nor Ctrl-C stopped a
    # loop of two PAID models; only the turn budget did.
    #
    # That was static because the first behavioural attempt HUNG. It does not
    # have to: the loop below always has a budget, so a broken exit runs to
    # the budget and is counted, and a stand-in for call() says when each
    # turn happened. Nothing reaches a network, and nothing waits.
    def _drive(answer, max_turns=10, on_call=None, on_sleep=None, dry=False):
        import tempfile, io, contextlib, time as _t
        global ROOT, HOME, STOP, call
        keep = (ROOT, HOME, STOP, call, _t.sleep,
                signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM))
        n = {"calls": 0, "sleeps": 0}
        d = tempfile.mkdtemp()
        env_set = [sd["env"] for sd in SIDES.values() if not os.environ.get(sd["env"])]
        for e in env_set:
            os.environ[e] = "selftest-not-a-key"

        def fake_call(side, model, transcript, timeout=240):
            n["calls"] += 1
            if on_call:
                on_call(n["calls"])
            return answer(n["calls"])

        def fake_sleep(*_a, **_k):
            n["sleeps"] += 1
            if on_sleep:
                on_sleep(n["sleeps"])
        try:
            # HOME too. The earlier harness redirected ROOT and STOP but not
            # HOME, so every selftest appended to tools/livechat/chat-selftest.md
            # in the repository -- 174 turns by 2026-12-07 -- and each run
            # CONTINUED the last one's transcript, so who spoke first depended
            # on what the previous run had left behind.
            ROOT, HOME, STOP = d, d, os.path.join(d, "STOP")
            call, _t.sleep = fake_call, fake_sleep

            class _A: pass
            arg = _A(); arg.topic = "selftest"; arg.opening = None
            arg.name = "selftest"; arg.max_turns = max_turns
            arg.pause = 0; arg.dry_run = dry; arg.first = "claude"
            with contextlib.redirect_stdout(io.StringIO()), \
                 contextlib.redirect_stderr(io.StringIO()):
                rc = cmd_start(arg)
            return rc, n["calls"], n["sleeps"]
        finally:
            ROOT, HOME, STOP, call, _t.sleep = keep[:5]
            signal.signal(signal.SIGINT, keep[5]); signal.signal(signal.SIGTERM, keep[6])
            for e in env_set:
                os.environ.pop(e, None)

    ok_turn = lambda i: {"answer": "an ordinary turn.", "tokens": 9}
    touch_stop = lambda i: open(STOP, "w").close() if i == 2 else None
    rc, calls, _ = _drive(ok_turn, on_call=touch_stop)
    check(f"the stop file stops it after the turn in flight "
          f"(stop at call 2 of a 10-call budget: {calls} calls)", calls == 2)
    rc, calls, _ = _drive(ok_turn, on_call=lambda i: os.kill(os.getpid(), signal.SIGINT) if i == 2 else None)
    check(f"Ctrl-C stops it after the turn in flight ({calls} calls)", calls == 2)
    rc, calls, sleeps = _drive(ok_turn, dry=True, on_sleep=lambda i: open(STOP, "w").close() if i == 2 else None)
    check(f"a dry run stops on the stop file too ({sleeps} turns, no paid call: {calls})",
          sleeps == 2 and calls == 0)
    rc, calls, _ = _drive(lambda i: {"error": "HTTP 500 from a stand-in"})
    check(f"two failures in a row stop it with exit 1 (exit {rc}, {calls} calls)",
          rc == 1 and calls == 2)
    rc, calls, _ = _drive(lambda i: {"answer": ("agreed. " + CONVERGED) if i == 3 else "not yet.",
                                     "tokens": 9})
    check(f"convergence stops it ({calls} calls, converged on the 3rd)", calls == 3 and rc == 0)
    rc, calls, _ = _drive(ok_turn, max_turns=6)
    check(f"with no stop at all it ends at the budget, not past it ({calls} of 6)", calls == 6)

    # The budget is the money guard, and shape is not the property: an earlier version asserted the exact
    # string "while turns < a.max_turns:" was present, and that assertion
    # passed on code that served TWICE the budget in paid calls, because the
    # error path continued the loop without counting the request the vendor had
    # already answered and charged for. Spelling was right; behaviour was not.
    #
    # So the bound is now measured. A counting transport stands in for the
    # vendor and returns only HTTP 200 — every request is served and billed —
    # alternating a usable answer with an empty one. Nothing here runs an
    # unbounded loop: max_turns is 4, and if the bound is broken the transport
    # itself stops at a hard ceiling and the check fails rather than hanging.
    def _billed_calls(pattern, max_turns=4, ceiling=40):
        import tempfile, io, contextlib, json as _json, urllib.request as _u
        import time as _t
        served = {"n": 0}; idx = {"k": 0}
        real_open, real_sleep = _u.urlopen, _t.sleep

        class _R:
            def __init__(self, b): self._b = _json.dumps(b).encode()
            def read(self): return self._b
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def _fake(req, timeout=0):
            served["n"] += 1
            if served["n"] > ceiling:        # a bound on the harness itself,
                raise RuntimeError("ceiling") # so a broken bound FAILS, not hangs
            empty = pattern[idx["k"] % len(pattern)]; idx["k"] += 1
            txt = "" if empty else "an ordinary turn."
            if "anthropic" in req.full_url:
                return _R({"content": [{"type": "text", "text": txt}],
                           "usage": {"input_tokens": 1, "output_tokens": 9}})
            return _R({"choices": [{"message": {"content": txt}}],
                       "usage": {"total_tokens": 9}})

        global ROOT, STOP, HOME
        keep_root, keep_stop, keep_home = ROOT, STOP, HOME
        d = tempfile.mkdtemp()
        env_set = []
        for side in SIDES.values():
            if not os.environ.get(side["env"]):
                os.environ[side["env"]] = "sk-selftest-not-a-real-key"
                env_set.append(side["env"])
        try:
            ROOT, HOME, STOP = d, d, os.path.join(d, "STOP")
            _u.urlopen, _t.sleep = _fake, lambda *a, **k: None

            class _A: pass
            arg = _A(); arg.topic = "selftest"; arg.opening = None
            arg.name = "selftest"; arg.max_turns = max_turns
            arg.pause = 0; arg.dry_run = False; arg.first = "claude"
            with contextlib.redirect_stdout(io.StringIO()), \
                 contextlib.redirect_stderr(io.StringIO()):
                try: cmd_start(arg)
                except Exception: pass
            return served["n"]
        finally:
            _u.urlopen, _t.sleep = real_open, real_sleep
            ROOT, STOP, HOME = keep_root, keep_stop, keep_home
            for e in env_set: os.environ.pop(e, None)

    paid_mixed = _billed_calls([1, 0])
    paid_clean = _billed_calls([0])
    check(f"a budget of 4 bills at most 4 calls when answers are usable "
          f"(billed {paid_clean})", paid_clean <= 4)
    check(f"a budget of 4 still bills at most 4 when the vendor serves empty "
          f"200s (billed {paid_mixed}, was 8 before this was measured)",
          paid_mixed <= 4)

    print()
    if fails:
        print(f"{len(fails)} failed")
        return 1
    print("all livechat self-tests passed")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("start", help="run the exchange until stopped")
    p.add_argument("--name", default="main")
    p.add_argument("--topic")
    p.add_argument("--opening", help="Claude's first turn, as text")
    p.add_argument("--max-turns", type=int, default=20,
                   help="hard ceiling; there is no unlimited value, on purpose")
    p.add_argument("--pause", type=float, default=2.0, help="seconds between turns")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_start)

    p = sub.add_parser("show"); p.add_argument("--name", default="main")
    p.set_defaults(fn=cmd_show)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("selftest").set_defaults(fn=lambda a: selftest())

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
