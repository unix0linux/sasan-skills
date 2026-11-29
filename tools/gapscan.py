#!/usr/bin/env python3
"""gapscan.py — reproduce the coverage claim this project is justified by, or fail loudly.

The README used to assert that MIRAS fills gaps "left open by the ~57,000
public skills on GitHub" and, nine lines later, by "78,829 SKILL.md files
across 1,148 repositories". Neither figure had a script, a data file or a log
anywhere in the repository, and GitHub's code-search total for
`filename:SKILL.md` read 8,765,440 on 2026-11-29. A project whose whole claim
is that nothing is asserted without a check someone else can run had, at its
most load-bearing point, a number nobody could check. This tool exists so that
the claim is either reproducible or withdrawn.

It also refuses to launder GitHub's own uncertainty. Code-search `total_count`
is an estimate over an index that excludes forks and much of the long tail, it
changes between identical calls, and it is capped. So this tool reports what
the API returned, with the query that produced it and the day it ran, and
calls it an estimate — never a census.

    python3 -I tools/gapscan.py --json tools/gapscan/latest.json
    python3 -I tools/gapscan.py --markdown
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Each row: the skill in this repo, and the code-search query whose result is
# the honest comparison for it. The query is part of the claim: change it and
# you have changed what the number means, so it is recorded with the number.
TOPICS = [
    ("linux-live-iso-builder", 'filename:SKILL.md "live-build"'),
    ("superforecasting", 'filename:SKILL.md "superforecasting"'),
    ("persian-language-pro", 'filename:SKILL.md "Persian"'),
    ("zk-proof-engineering", 'filename:SKILL.md "zero-knowledge"'),
    ("antivirus-engine", 'filename:SKILL.md "antivirus"'),
    ("deep-web-research", 'filename:SKILL.md "OSINT"'),
    ("kaveh", 'filename:SKILL.md "reverse engineering"'),
    ("space-systems-engineering", 'filename:SKILL.md "delta-v"'),
    ("radio-satellite-comms", 'filename:SKILL.md "GNU Radio"'),
    ("artificial-life-lab", 'filename:SKILL.md "artificial life"'),
]


def gh_count(query: str) -> dict:
    """One code-search count, or the reason there isn't one."""
    try:
        p = subprocess.run(
            ["gh", "api", "-X", "GET", "search/code",
             "-f", f"q={query}", "-f", "per_page=1", "--jq", ".total_count"],
            capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)[:160]}
    if p.returncode != 0:
        return {"error": (p.stderr or "gh failed").strip()[:160]}
    try:
        return {"count": int((p.stdout or "").strip())}
    except ValueError:
        return {"error": f"unparsable: {(p.stdout or '')[:60]!r}"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", metavar="PATH", help="also write the raw result here")
    ap.add_argument("--markdown", action="store_true")
    a = ap.parse_args(argv)

    ran = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")
    rows, failed = [], 0
    for skill, query in TOPICS:
        got = gh_count(query)
        if "error" in got:
            failed += 1
        rows.append({"skill": skill, "query": query, **got})

    out = {"ran_on": ran, "source": "GitHub code search total_count",
           "caveat": "an estimate over an index that excludes forks, varies "
                     "between identical calls, and is capped; not a census",
           "rows": rows}

    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=2)

    if a.markdown:
        print(f"Public `SKILL.md` files mentioning each subject — GitHub code search, {ran}.")
        print("Counts are GitHub's own estimates, not a census.\n")
        print("| Subject | Query | Files GitHub reports | This repo |")
        print("|---|---|---|---|")
        for r in rows:
            n = r.get("count")
            print(f"| {r['skill']} | `{r['query']}` | "
                  f"{('**' + str(n) + '**') if n is not None else 'lookup failed'} | "
                  f"`{r['skill']}` |")
    else:
        print(f"GitHub code search, {ran} — estimates, not a census")
        for r in rows:
            n = r.get("count")
            print(f"  {r['skill']:<28} {str(n) if n is not None else 'FAILED':>10}   {r['query']}")

    if failed == len(rows):
        print("\nevery lookup failed: this measured nothing", file=sys.stderr)
        return 1
    if failed:
        print(f"\n{failed} of {len(rows)} lookups failed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
