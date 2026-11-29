#!/usr/bin/env python3
"""claimcheck.py — catch the drift that a headline count hides.

`skillcheck.py` verifies that a skill names a tool. `inventory.py` reads
"12/15 verified" out of the prose and believes it. Neither runs the tool. On
2026-11-29 that gap was live: `sasan-world-libraries` listed Semantic Scholar
as verified and Library of Congress as unreachable, while a real run of
`libcheck.py` returned 429 for Semantic Scholar and 200 for Library of
Congress. Two rows had swapped and the total stayed 12/15, so every existing
check passed and nothing noticed.

The lesson is that a stable number is not a stable claim. This tool therefore
compares **membership**, not totals: it runs the tool a skill cites, reads the
set of things the skill says passed, and fails when the two sets differ — even
when they are the same size.

It checks what it can actually run, and says what it skipped rather than
counting a skip as a pass.

    python3 -I tools/claimcheck.py                 # all checks
    python3 -I tools/claimcheck.py --only counts   # one family
    python3 -I tools/claimcheck.py --selftest      # no network
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def run(args: list[str], timeout: int = 420) -> tuple[int, str]:
    try:
        p = subprocess.run([sys.executable, "-I"] + args, cwd=ROOT,
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 124, f"{type(exc).__name__}: {exc}"
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# --- the comparison that matters ---------------------------------------------
def compare_sets(claimed: set[str], actual: set[str]) -> tuple[bool, str]:
    """Equal sets pass. Equal sizes with different members must not."""
    missing = sorted(claimed - actual)   # the skill says it works; it does not
    extra = sorted(actual - claimed)     # it works; the skill does not say so
    if not missing and not extra:
        return True, f"{len(claimed)} members match"
    parts = []
    if missing:
        parts.append("claimed but failing: " + ", ".join(missing))
    if extra:
        parts.append("passing but undocumented: " + ", ".join(extra))
    same = " (and the totals are identical, which is how this hid)" \
        if len(claimed) == len(actual) else ""
    return False, "; ".join(parts) + same


# --- check 1: the library endpoint table -------------------------------------
# Names as libcheck.py prints them, mapped to the names the skill writes.
ALIASES = {
    "openalex works": "openalex", "crossref works": "crossref",
    "arxiv api": "arxiv", "open library search": "open library",
    "internet archive": "internet archive", "gutendex (gutenberg)": "gutendex",
    "semantic scholar": "semantic scholar", "hathitrust bib": "hathitrust",
    "wikidata sparql": "wikidata", "europeana record": "europeana",
    "library of congress": "library of congress", "gallica sru (bnf)": "gallica",
    "doaj articles": "doaj", "pubmed esearch": "pubmed",
    "clinicaltrials v2": "clinicaltrials",
}


def check_endpoints() -> dict:
    rc, out = run(["tools/libcheck.py"])
    if rc == 124 or not out.strip():
        return {"name": "library endpoints: documented set vs a live run",
                "skipped": f"libcheck.py did not complete ({out[:80]})"}
    actual = set()
    for line in out.splitlines():
        if "|" not in line:
            continue
        cells = [c.strip() for c in line.split("|")]
        if len(cells) >= 4 and cells[3].startswith("PASS"):
            actual.add(ALIASES.get(cells[0].lower(), cells[0].lower()))

    body = read("skills/sasan-world-libraries/SKILL.md")

    def names(pattern):
        m = re.search(pattern, body)
        if not m:
            return None
        out = set()
        for raw in m.group("list").split(","):
            n = raw.strip().rstrip(".").lower()
            n = re.sub(r"\s*(bib api|e-utilities|sparql|\.gov v2)$", "", n).strip()
            if n:
                out.add(ALIASES.get(n, n))
        return out

    head = re.search(r"\*\*Stable[^(]*\((?P<n>\d+)/(?P<total>\d+)\):\*\*", body)
    claimed = names(r"\*\*Stable[^:]*:\*\*(?P<list>.+?)\n")
    # An endpoint may only be excused from the comparison if the skill itself
    # declares it unstable. That declaration is the claim being checked.
    volatile = names(r"\*\*Intermittent[^:]*:\*\*(?P<list>.+?)\n") or set()
    if not claimed or not head:
        return {"name": "library endpoints: documented set vs a live run",
                "skipped": "no '**Stable ... (n/total):**' list found in the skill"}

    label = "library endpoints: stable set vs a live run"
    if len(claimed) != int(head.group("n")):
        return {"name": label, "ok": False,
                "detail": f"the header says {head.group('n')} stable endpoints "
                          f"but the list names {len(claimed)}"}
    if len(claimed) + len(volatile) != int(head.group("total")):
        return {"name": label, "ok": False,
                "detail": f"stable {len(claimed)} + intermittent {len(volatile)} "
                          f"does not reach the stated total of {head.group('total')}"}
    ok, detail = compare_sets(claimed, actual - volatile)
    return {"name": f"{label} ({len(volatile)} excused as intermittent)",
            "ok": ok, "detail": detail}


# --- check 2: every published suite count --------------------------------
def check_counts() -> dict:
    runner = read("tools/run_all_tests.sh")
    real = len(re.findall(r"^run\s+\"", runner, re.M))
    sites = [
        ("README.md", r"ZAL-TEST-SUITE:\s*(\d+)\s*suites"),
        ("skills/zal-os/SKILL.md", r"ZAL-TEST-SUITE,\s*(\d+)\s*suites"),
        # PROFILE.md is pasted by hand into the owner's GitHub profile repo,
        # so a stale number here is published somewhere this repo cannot reach.
        ("PROFILE.md", r"\*\*(\d+)\s+runnable test suites\*\*"),
    ]
    bad = []
    for rel, pat in sites:
        for found in re.findall(pat, read(rel)):
            if int(found) != real:
                bad.append(f"{rel} says {found}")
    words = {"twenty-four": 24, "twenty-five": 25, "twenty-six": 26,
             "twenty-seven": 27, "twenty-eight": 28, "twenty-nine": 29, "thirty": 30}
    for rel in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
        for w, n in words.items():
            if re.search(w + r"\s+runnable\s+test\s+suites", read(rel), re.I) and n != real:
                bad.append(f"{rel} says {w}")
    return {"name": f"published suite count vs the {real} in run_all_tests.sh",
            "ok": not bad,
            "detail": "matches everywhere" if not bad else "; ".join(bad)}


# --- check 3: organ count claimed in prose vs what the tool reports -----------
def check_organs() -> dict:
    rc, out = run(["tools/zalos/zalcore.py", "--status"], timeout=120)
    m = re.search(r"(\d+)\s*/\s*(\d+)\s+organs active", out)
    if not m:
        return {"name": "organ count: README vs zalcore.py",
                "skipped": f"zalcore.py printed no organ total (rc={rc})"}
    real = f"{m.group(1)}/{m.group(2)}"
    bad = [f"README.md says {c}" for c in
           re.findall(r"organs that exist\s*—\s*(\d+/\d+)\s*verified", read("README.md"))
           if c != real]
    return {"name": f"organ count: README vs zalcore.py ({real})",
            "ok": not bad, "detail": "matches" if not bad else "; ".join(bad)}


# --- check 4: a skill may not claim a count without a tool that produces it ---
def check_unsourced() -> dict:
    offenders = []
    for d in sorted(os.listdir(os.path.join(ROOT, "skills"))):
        rel = f"skills/{d}/SKILL.md"
        if not os.path.exists(os.path.join(ROOT, rel)):
            continue
        body = read(rel)
        counts = re.findall(r"\b(\d+\s*/\s*\d+)\b[^.\n]{0,40}verified", body)
        if counts and not re.search(r"tools/[\w/]+\.(py|sh)", body):
            offenders.append(f"{d} claims {counts[0]} and names no tool")
    return {"name": "no verified count without a tool that produces it",
            "ok": not offenders,
            "detail": "clean" if not offenders else "; ".join(offenders)}


CHECKS = {"endpoints": check_endpoints, "counts": check_counts,
          "organs": check_organs, "unsourced": check_unsourced}


def selftest() -> int:
    """compare_sets is the whole idea, so it is what the self-test attacks."""
    cases = [
        ("identical sets pass", ({"a", "b"}, {"a", "b"}), True),
        ("a claimed member that fails is caught", ({"a", "b"}, {"a"}), False),
        ("an undocumented pass is caught", ({"a"}, {"a", "b"}), False),
        ("SAME SIZE, swapped members is caught", ({"a", "b"}, {"a", "c"}), False),
        ("empty against empty passes", (set(), set()), True),
        ("claimed with nothing passing is caught", ({"a"}, set()), False),
    ]
    fails = []
    for name, (c, a), want in cases:
        got, detail = compare_sets(c, a)
        bad = got != want
        print(("  FAIL  " if bad else "  PASS  ") + name + (f"   -> {detail}" if bad else ""))
        if bad:
            fails.append(name)
    got, detail = compare_sets({"a", "b"}, {"a", "c"})
    if "identical" not in detail:
        print("  FAIL  the same-size case explains why it hid"); fails.append("explains")
    else:
        print("  PASS  the same-size case explains why it hid")
    print()
    if fails:
        print(f"{len(fails)} failed"); return 1
    print("all claimcheck self-tests passed")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", choices=sorted(CHECKS))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()

    todo = [a.only] if a.only else list(CHECKS)
    results = [CHECKS[k]() for k in todo]
    if a.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            if "skipped" in r:
                print(f"  SKIP  {r['name']}\n          {r['skipped']}")
            else:
                print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['name']}\n          {r['detail']}")
    failed = [r for r in results if not r.get("ok", True) and "skipped" not in r]
    skipped = [r for r in results if "skipped" in r]
    print(f"\n{len(results) - len(failed) - len(skipped)} passed, {len(failed)} failed, "
          f"{len(skipped)} skipped of {len(results)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
