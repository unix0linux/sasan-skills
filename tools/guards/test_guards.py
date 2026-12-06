#!/usr/bin/env python3
"""test_guards.py — the things that stop something, which nothing was testing.

Two independent mutation experiments on 2026-11-29 scored 5 of 6, and the two
survivors were both guards: a turn budget in livechat.py (mine) and a missing
call timeout (Codex's, found on main without seeing my result). Different
files, same class. That is not a coincidence worth one patch each; it is a
blind spot worth a test that covers the class.

A guard is code whose job is that something does NOT happen: a budget, a
timeout, a stop condition, a redaction, a refusal. It is harder to test than
ordinary logic, because its success looks like nothing happening — so it is
exactly the code most likely to be removed without anyone noticing.

This file asserts the guards structurally, across the whole tool set, so a new
tool that forgets one fails here rather than in production.
"""
from __future__ import annotations

import ast
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  PASS  " if cond else "  FAIL  ") + name
          + (f"\n          {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def tools(include_tests: bool = False) -> list[str]:
    out = []
    for pat in ("tools/*.py", "tools/*/*.py"):
        for p in sorted(glob.glob(os.path.join(ROOT, pat))):
            base = os.path.basename(p)
            if not include_tests and (base.startswith("test_") or "/test_" in p):
                continue
            out.append(p)
    return out


def rel(p: str) -> str:
    return os.path.relpath(p, ROOT)


# --- guard 1: nothing may block forever --------------------------------------
# Codex found that this tuple missed `build_opener(...).open(...)` — the real
# path in zalos/zal.py — and that the mere presence of a `timeout` keyword
# accepts `timeout=None`, which blocks forever. Both are fixed below: `.open`
# is matched, and the value is inspected, not just the keyword's presence.
BLOCKING = ("subprocess.run", "urlopen", "request.urlopen",
            "subprocess.check_output", "subprocess.call", ".open")


def test_every_blocking_call_has_a_timeout() -> None:
    bad = []
    # Tests included, for this guard only: they were skipped, and
    # test_kaveh.py carried four subprocess calls with no timeout that it
    # never saw. A hung test hangs the suite exactly as a hung tool does.
    for p in tools(include_tests=True):
        try:
            tree = ast.parse(open(p, encoding="utf-8").read())
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue
            name = ast.unparse(n.func)
            if not name.endswith(BLOCKING):
                continue
            # `.open` also matches open() on a file object; require that the
            # call sits on an opener or a request, which is what blocks.
            if name.endswith(".open") and "opener" not in name and "request" not in name.lower():
                continue
            kw = {k.arg: k.value for k in n.keywords}
            if "timeout" not in kw:
                bad.append(f"{rel(p)}:{n.lineno} (no timeout)")
            elif isinstance(kw["timeout"], ast.Constant) and kw["timeout"].value is None:
                bad.append(f"{rel(p)}:{n.lineno} (timeout=None blocks forever)")
    check("every network or subprocess call has a timeout", not bad,
          "no timeout at: " + ", ".join(bad))


# --- guard 2: no loop over a paid API without a ceiling ----------------------
def test_paid_loops_are_bounded() -> None:
    bad = []
    for p in tools():
        src = open(p, encoding="utf-8").read()
        if not re.search(r"api\.(openai|anthropic|x\.ai|mistral|deepseek)", src):
            continue
        for m in re.finditer(r"while\s+([^\n:]+):", src):
            cond = m.group(1)
            if re.search(r"\b(True|1)\s*$", cond.strip()):
                bad.append(f"{rel(p)}: `while {cond.strip()}`")
            elif re.search(r"<\s*\d{4,}", cond):
                bad.append(f"{rel(p)}: `while {cond.strip()}` — a large literal is not a budget")
    check("no unbounded loop in a tool that calls a paid API", not bad,
          "; ".join(bad))


# --- guard 3: a key never reaches disk or the terminal -----------------------
def test_key_handling_tools_redact() -> None:
    bad = []
    for p in tools():
        src = open(p, encoding="utf-8").read()
        if "API_KEY" not in src:
            continue
        name = rel(p)
        tree = ast.parse(src)
        fn = next((n for n in ast.walk(tree)
                   if isinstance(n, ast.FunctionDef) and n.name == "redact"), None)
        if fn is None:
            bad.append(f"{name}: reads a key and has no redact()")
            continue
        # Checking that the NAME appears is not checking that it is USED — the
        # first version of this test passed while the redaction call had been
        # deleted and only its definition remained. So: walk redact's body and
        # require a regex substitution actually on the return path.
        body = ast.unparse(fn)
        has_sub = any(isinstance(n, ast.Call) and ast.unparse(n.func).endswith(".sub")
                      for n in ast.walk(fn))
        if not has_sub:
            bad.append(f"{name}: redact() performs no pattern substitution, "
                       f"so a partially masked key survives it")
        # Codex: a correct redact() proves nothing if the text never reaches it.
        # Every value written to a database or printed must pass through it.
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call):
                continue
            fname = ast.unparse(call.func)
            if not (fname.endswith("execute") and "INSERT" in ast.unparse(call).upper()):
                continue
            args = ast.unparse(call)
            if "answer" in args and "redact" not in args:
                bad.append(f"{name}:{call.lineno}: a vendor's answer is stored "
                           f"without passing through redact()")
        if not re.search(r"return\s+\w+\.sub\(|return\s+\w*KEY\w*\.sub\(", body):
            if "return out" in body and not has_sub:
                bad.append(f"{name}: redact() returns its input unchanged")
        # and the key must never be an argument
        if re.search(r"add_argument\(\s*[\"']--(api[-_]?key|key|token)", src):
            bad.append(f"{name}: accepts a key as a command-line argument")
    check("a tool that handles a key redacts it, including masked forms", not bad,
          "; ".join(bad))


# --- guard 4: a stop condition must be reachable -----------------------------
def test_stop_conditions_exist() -> None:
    bad = []
    for p in tools():
        src = open(p, encoding="utf-8").read()
        # Scope by STRUCTURE, not by text. This used to be
        #     if "STOP" not in src or "while " not in src: continue
        # which reads prose: tools/zalos/deskdata.py has no loop at all and was
        # pulled into this guard because its docstring contains the words
        # "STOP" and "while running". It then demanded signal handlers from a
        # read-only JSON reader. A guard whose scope is decided by a substring
        # judges files it has never looked at.
        #
        # The property is: a process that sits in a loop making paid or network
        # calls must be stoppable from outside it. So the scope is a real loop
        # AND a real outbound call, both read from the syntax tree.
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue                      # compilecheck.py owns that failure
        # A `for` over a finite local collection is not the thing this guard
        # exists for. Measured: libcheck, outsider and srcsearch have zero
        # `while` loops and only `for` loops over fixed endpoint lists, and
        # guard 1 separately requires every one of their calls to carry a
        # timeout, so each is bounded twice over. The hazard is a loop whose
        # trip count is not known before it starts — a `while` — because that
        # is the one that can keep spending until something outside it says
        # stop. Scoping this guard to any loop at all reported those three as
        # unstoppable and said nothing true about them.
        has_loop = any(isinstance(n, ast.While) for n in ast.walk(tree))
        # Narrow on purpose. The first version of this detector matched any
        # attribute named get/post/request, so every `dict.get(...)` in the
        # repository counted as an outbound call and this guard reported 20
        # files — including a JSON reader — as unstoppable network loops. A
        # detector that over-matches is as useless as one that under-matches,
        # and it is louder about it.
        def _is_network(n):
            if not isinstance(n, ast.Call):
                return False
            f = n.func
            if isinstance(f, ast.Attribute):
                if f.attr == "urlopen":
                    return True
                if f.attr in ("get", "post", "put") and isinstance(f.value, ast.Name) \
                        and f.value.id in ("requests", "httpx", "session"):
                    return True
            return False

        calls_out = any(_is_network(n) for n in ast.walk(tree))
        if not (has_loop and calls_out):
            continue
        name = rel(p)
        # Any external stop mechanism counts, not one spelling of it. The
        # earlier version demanded the literal `os.path.exists(STOP)`, so
        # tools/zalos/zal.py — which IS stoppable, by a Path argument, and
        # whose tests prove a stop file halts it and records the request —
        # would have been reported as having none.
        # Structural, because a substring list is not a property. The version
        # before this accepted any of five spellings anywhere in the file, and
        # a mutation that removed the stop-file check from the loop AND renamed
        # one marker still passed, because another spelling survived elsewhere
        # in the file. That is the presence-instead-of-behaviour trap for the
        # fourth time in two days, this time inside the guard meant to catch
        # it. So the question asked here is about the LOOP: does its body
        # contain a branch that consults something outside the loop and leaves?
        def _leaves(node):
            return any(isinstance(n, (ast.Break, ast.Return)) for n in ast.walk(node))

        def _consults_outside(test):
            for n in ast.walk(test):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                        and n.func.attr in ("exists", "is_file", "is_set"):
                    return True            # a file or an event, checked live
                if isinstance(n, ast.Name) and n.id in ("stopping", "halted", "stop"):
                    return True            # a flag a signal handler can set
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) \
                        and n.func.id == "halted":
                    return True
            return False

        # The check's NAME says "by file and by signal", so both are asked
        # separately. Collapsing them into one boolean let a mutation that
        # deleted the stop-file check pass on the strength of the signal flag
        # alone — true, but not what the name claims, and a check whose name
        # over-promises is how four of yesterday's findings hid.
        def _branch_in_a_loop(pred):
            for w in (n for n in ast.walk(tree) if isinstance(n, ast.While)):
                for n in ast.walk(w):
                    if isinstance(n, ast.If) and pred(n.test) and _leaves(n):
                        return True
            return False

        def _file_test(test):
            return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                       and n.func.attr in ("exists", "is_file")
                       for n in ast.walk(test))

        def _flag_test(test):
            for n in ast.walk(test):
                if isinstance(n, ast.Name) and n.id in ("stopping", "halted", "stop"):
                    return True
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) \
                        and n.func.id == "halted":
                    return True
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                        and n.func.attr == "is_set":
                    return True
            return False

        if not _branch_in_a_loop(_file_test):
            bad.append(f"{name}: no loop branch checks a stop FILE and leaves")
        if not _branch_in_a_loop(_flag_test):
            bad.append(f"{name}: no loop branch checks a stop FLAG and leaves")
        elif "signal" in src:
            for sig in ("SIGINT", "SIGTERM"):
                if f"signal.signal(signal.{sig}" not in src:
                    bad.append(f"{name}: has a stop flag but no {sig} handler to set it")
        # Again: presence is not coverage. Removing only the SIGINT handler left
        # "signal.signal" in the file and the first version of this test passed,
        # while Ctrl-C had stopped working. Both signals are named explicitly.
        # Signal handlers are a requirement for a process that SITS in the
        # loop itself, not for a function a caller drives. zalos/zal.py takes a
        # stop path from its caller and is stoppable; demanding that a library
        # function install process-wide handlers would be wrong, and the
        # earlier scope rule demanded exactly that.
        own_loop_at_top = "signal" in src or "__main__" in src and any(
            isinstance(n, (ast.While,)) for n in ast.walk(tree))
        if own_loop_at_top and "signal" in src:
            for sig in ("SIGINT", "SIGTERM"):
                if f"signal.signal(signal.{sig}" not in src:
                    bad.append(f"{name}: installs signal handling but not for {sig}")
    check("a long-running loop can be stopped by file and by signal", not bad,
          "; ".join(bad))


# --- guard 5: the guards above are themselves present ------------------------
def test_this_file_covers_what_it_claims() -> None:
    src = open(os.path.abspath(__file__), encoding="utf-8").read()
    names = re.findall(r"^def (test_\w+)", src, re.M)
    check(f"this file defines more than one guard test ({len(names)})", len(names) >= 5)
    check("every guard test is actually called in main",
          all(n + "()" in src.split("def main")[-1] for n in names if n != "main"),
          "a test defined but never run is not a test")


def main() -> int:
    print("guards — the code whose success looks like nothing happening")
    test_every_blocking_call_has_a_timeout()
    test_paid_loops_are_bounded()
    test_key_handling_tools_redact()
    test_stop_conditions_exist()
    test_this_file_covers_what_it_claims()
    print()
    if FAILS:
        print(f"{len(FAILS)} failed: " + ", ".join(FAILS))
        return 1
    print("all guard checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
