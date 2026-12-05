#!/usr/bin/env python3
"""usagepredict.py — ask the collection's author the one question nobody asked.

A council of agents on 2026-11-29 put it sharply: 26 skills exist and nobody has
ever used one for a real task. A project with one skill and three users has
learned something; a project with 26 skills and no users has learned nothing 26
times. The question that settles it costs nothing: does the author himself reach
for `superforecasting` or `zal-bios` in an ordinary week?

This turns that into a scored forecast instead of an argument. You write, today,
how likely you are to invoke each skill for a real task in the next fourteen
days. In fourteen days you mark what actually happened, and `ledger.py` scores
your calibration — the same instrument this repo already uses to score
predictions, applied to the author's beliefs about his own work.

What makes it useful is that it can hurt. If you put 0.8 on a skill and never
touch it, the skill's problem now has a number instead of a defence.

    python3 -I tools/usagepredict.py init        # a file with one line per skill
    # edit tools/usage/predictions.tsv: put a probability on each line
    python3 -I tools/usagepredict.py commit      # writes them into the ledger
    # ... fourteen days of ordinary work, logging what you actually invoke ...
    python3 -I tools/usagepredict.py resolve --used superforecasting,kaveh
    python3 -I tools/usagepredict.py score
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(ROOT, "tools", "usage", "predictions.tsv")
LEDGER = os.path.join(ROOT, "tools", "zalos", "ledger.py")
DB = os.path.join(ROOT, "tools", "usage", "usage.db")
MISSION = "self-usage-14d"
HORIZON = 14


def skills() -> list[str]:
    d = os.path.join(ROOT, "skills")
    return sorted(s for s in os.listdir(d)
                  if os.path.exists(os.path.join(d, s, "SKILL.md")))


def ledger(*args: str) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-I", LEDGER, "--db", DB, *args],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def cmd_init(a) -> int:
    os.makedirs(os.path.dirname(TSV), exist_ok=True)
    if os.path.exists(TSV) and not a.force:
        print(f"{TSV} already exists; pass --force to overwrite it")
        return 2
    due = (_dt.date.today() + _dt.timedelta(days=HORIZON)).isoformat()
    with open(TSV, "w", encoding="utf-8") as fh:
        fh.write(f"# One line per skill. Put your honest probability in column 2.\n"
                 f"# 0.05 means 'almost certainly not'; 0.95 means 'almost certainly yes'.\n"
                 f"# 0 and 1 are refused by the ledger: nothing is certain.\n"
                 f"# The claim is: I will invoke this skill at least once, for a real task\n"
                 f"# that is NOT about this repository, on or before {due}.\n"
                 f"# Guessing a flat 0.5 everywhere wastes the exercise - the score only\n"
                 f"# means something if the numbers differ from each other.\n"
                 f"#\n# skill\tprobability\n")
        for s in skills():
            fh.write(f"{s}\t\n")
    n = len(skills())
    print(f"wrote {TSV} with {n} skills, due {due}")
    print("fill in column 2, then: python3 -I tools/usagepredict.py commit")
    return 0


def parse() -> tuple[list[tuple[str, float]], list[str]]:
    rows, blank = [], []
    with open(TSV, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            name = parts[0].strip()
            raw = parts[1].strip() if len(parts) > 1 else ""
            if not raw:
                blank.append(name)
                continue
            try:
                p = float(raw)
            except ValueError:
                blank.append(f"{name} (not a number: {raw!r})")
                continue
            rows.append((name, p))
    return rows, blank


def cmd_commit(a) -> int:
    if not os.path.exists(TSV):
        print("no predictions file; run `init` first", file=sys.stderr)
        return 2
    rows, blank = parse()
    if blank:
        print(f"{len(blank)} skills have no probability yet: " + ", ".join(blank[:6])
              + ("..." if len(blank) > 6 else ""), file=sys.stderr)
        print("fill every line, or delete the ones you are not predicting", file=sys.stderr)
        return 2
    if len(set(p for _, p in rows)) == 1:
        print(f"every probability is {rows[0][1]} — a flat guess cannot be scored "
              "for calibration. Make them differ.", file=sys.stderr)
        return 2
    due = (_dt.date.today() + _dt.timedelta(days=HORIZON)).isoformat()
    ok = 0
    for name, p in rows:
        rc, out = ledger("predict", "--mission", MISSION, "--agent", "owner",
                         "--claim", f"I invoke `{name}` for a real task by {due}",
                         "--p", str(p), "--due", due)
        if rc == 0:
            ok += 1
        else:
            print(f"  ! {name}: {out.strip()[:120]}", file=sys.stderr)
    print(f"{ok}/{len(rows)} predictions recorded in {DB}, due {due}")
    print(f"on {due}: python3 -I tools/usagepredict.py resolve --used <comma,list>")
    return 0 if ok == len(rows) else 1


def cmd_resolve(a) -> int:
    used = {s.strip() for s in (a.used or "").split(",") if s.strip()}
    unknown = used - set(skills())
    if unknown:
        print("not skills in this repo: " + ", ".join(sorted(unknown)), file=sys.stderr)
        return 2
    rows, _ = parse()
    if not rows:
        print("nothing to resolve", file=sys.stderr)
        return 2
    rc, out = ledger("score", "--mission", MISSION)
    print(out.strip() or "(ledger said nothing)")
    print(f"\nyou marked {len(used)} of {len(rows)} skills as used: "
          + (", ".join(sorted(used)) if used else "none"))
    print("resolve each row with ledger.py directly to get the Brier score:")
    print(f"  python3 -I {os.path.relpath(LEDGER, ROOT)} --db "
          f"{os.path.relpath(DB, ROOT)} resolve --id <id> --outcome true|false")
    if not used:
        print("\nIf none were used in fourteen days, that is the finding. The next move "
              "is to retire skills, not to add one.")
    return 0


def cmd_score(a) -> int:
    rc, out = ledger("score", "--mission", MISSION)
    print(out.strip() or "(no resolved predictions yet)")
    rc2, out2 = ledger("calib", "--mission", MISSION)
    print(out2.strip() or "")
    return 0


def selftest() -> int:
    fails = []

    def check(name, cond):
        print(("  PASS  " if cond else "  FAIL  ") + name)
        if not cond:
            fails.append(name)

    s = skills()
    check(f"finds every skill in skills/ ({len(s)})", len(s) >= 20 and "miras" in s)
    check("the ledger it writes to exists", os.path.exists(LEDGER))

    import tempfile
    global TSV
    keep = TSV
    with tempfile.TemporaryDirectory() as td:
        TSV = os.path.join(td, "p.tsv")
        with open(TSV, "w", encoding="utf-8") as fh:
            fh.write("# c\na\t0.7\nb\t\nc\tnope\n")
        rows, blank = parse()
        check("reads a filled row", rows == [("a", 0.7)])
        check("reports a blank row rather than assuming a value", "b" in blank)
        check("reports a non-numeric row instead of crashing",
              any("nope" in x for x in blank))
        with open(TSV, "w", encoding="utf-8") as fh:
            fh.write("a\t0.5\nb\t0.5\n")
        rows, blank = parse()
        check("a flat guess is detectable", len({p for _, p in rows}) == 1)
    TSV = keep

    print()
    if fails:
        print(f"{len(fails)} failed")
        return 1
    print("all usagepredict self-tests passed")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("--force", action="store_true"); p.set_defaults(fn=cmd_init)
    sub.add_parser("commit").set_defaults(fn=cmd_commit)
    p = sub.add_parser("resolve"); p.add_argument("--used", default=""); p.set_defaults(fn=cmd_resolve)
    sub.add_parser("score").set_defaults(fn=cmd_score)
    sub.add_parser("selftest").set_defaults(fn=lambda a: selftest())
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
