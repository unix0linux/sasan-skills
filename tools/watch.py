#!/usr/bin/env python3
"""watch.py — the ledger and differ behind the weekly market watch.

A weekly report that re-describes the landscape is worthless; the only useful
output is **what changed since last week**, and that needs memory. This tool is
that memory, plus the comparison. It deliberately does two things and not three:

  * it fetches the numbers that can be fetched exactly (GitHub stars, forks,
    last push) through `gh search repos "repo:owner/name"`, which works where
    `gh api repos/<other>` is blocked by the session proxy;
  * it records observations an agent had to research by hand (a price, a new
    entrant, a licence change) with the URL they came from.

It does not scrape pricing pages or invent trend lines. Everything it stores is
either machine-read or carries the source it was read from, so next week's diff
is auditable rather than assertive.

    python3 -I tools/watch.py init                      # from watch.yaml
    python3 -I tools/watch.py fetch                      # GitHub numbers -> new snapshot
    python3 -I tools/watch.py record --source X --metric price_usd --value 20 --url ...
    python3 -I tools/watch.py diff                       # last two snapshots
    python3 -I tools/watch.py report --markdown
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(HERE, "watch", "watch.db")
DEFAULT_LIST = os.path.join(HERE, "watch", "watch.yaml")

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, ref TEXT NOT NULL,
    note TEXT, added_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(
    id INTEGER PRIMARY KEY AUTOINCREMENT, taken_at TEXT NOT NULL, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS obs(
    snapshot INTEGER NOT NULL, source TEXT NOT NULL, metric TEXT NOT NULL,
    value TEXT, url TEXT, observed_at TEXT NOT NULL,
    PRIMARY KEY (snapshot, source, metric));
"""


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db


# --- the watch list -----------------------------------------------------------
# A deliberately tiny subset of YAML: "- id: x" blocks with flat "key: value"
# lines. Depending on PyYAML for four keys would add an install step to a tool
# whose whole point is to run unattended every week.
def parse_list(text: str) -> list[dict]:
    items: list[dict] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        m = re.match(r"\s*-\s*(\w+)\s*:\s*(.*)$", line)
        if m:
            items.append({m.group(1): m.group(2).strip().strip("'\"")})
            continue
        m = re.match(r"\s+(\w+)\s*:\s*(.*)$", line)
        if m and items:
            items[-1][m.group(1)] = m.group(2).strip().strip("'\"")
    return [i for i in items if "id" in i]


def cmd_init(a) -> int:
    with open(a.list, encoding="utf-8") as fh:
        items = parse_list(fh.read())
    db = connect(a.db)
    added = 0
    for it in items:
        kind = it.get("kind", "github_repo")
        ref = it.get("ref", it["id"])
        cur = db.execute(
            "INSERT OR IGNORE INTO sources(id,kind,ref,note,added_at) VALUES(?,?,?,?,?)",
            (it["id"], kind, ref, it.get("note", ""), now()))
        added += cur.rowcount
    seal(db)
    total = db.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    print(f"watch list: {total} sources ({added} new) in {a.db}")
    return 0


# --- fetching the numbers that can be fetched ---------------------------------
def gh_repo(ref: str) -> dict | None:
    """One repository's public counters, via a search restricted to it."""
    try:
        out = subprocess.run(
            ["gh", "search", "repos", f"repo:{ref}", "--json",
             "fullName,stargazersCount,forksCount,pushedAt"],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}
    if out.returncode != 0:
        return {"error": (out.stderr or "gh failed").strip()[:200]}
    try:
        rows = json.loads(out.stdout or "[]")
    except json.JSONDecodeError:
        return {"error": "gh returned unparsable json"}
    for r in rows:
        if r.get("fullName", "").lower() == ref.lower():
            return r
    return None  # searchable but not found: a rename or a deletion, which is news


def cmd_fetch(a) -> int:
    db = connect(a.db)
    rows = db.execute("SELECT id,ref FROM sources WHERE kind='github_repo'").fetchall()
    if not rows:
        print("no github_repo sources; run init first", file=sys.stderr)
        return 2
    snap = db.execute("INSERT INTO snapshots(taken_at,kind) VALUES(?,?)",
                      (now(), "fetch")).lastrowid
    ok = gone = failed = 0
    for sid, ref in rows:
        info = gh_repo(ref)
        url = f"https://github.com/{ref}"
        if info is None:
            db.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?,?,?,?)",
                       (snap, sid, "present", "no", url, now()))
            gone += 1
            continue
        if "error" in info:
            failed += 1
            print(f"  ! {ref}: {info['error']}", file=sys.stderr)
            continue
        for metric, key in (("stars", "stargazersCount"), ("forks", "forksCount"),
                            ("last_push", "pushedAt")):
            db.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?,?,?,?)",
                       (snap, sid, metric, str(info.get(key, "")), url, now()))
        db.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?,?,?,?)",
                   (snap, sid, "present", "yes", url, now()))
        ok += 1
    seal(db)
    print(f"snapshot {snap}: {ok} fetched, {gone} not found, {failed} failed")
    if failed and not ok:
        return 1  # a run that measured nothing must not look like a success
    return 0


def cmd_record(a) -> int:
    db = connect(a.db)
    if not db.execute("SELECT 1 FROM sources WHERE id=?", (a.source,)).fetchone():
        db.execute("INSERT INTO sources(id,kind,ref,note,added_at) VALUES(?,?,?,?,?)",
                   (a.source, a.kind, a.source, "recorded by hand", now()))
    snap = a.snapshot
    if snap is None:
        row = db.execute("SELECT id FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
        snap = row[0] if row else db.execute(
            "INSERT INTO snapshots(taken_at,kind) VALUES(?,?)", (now(), "manual")).lastrowid
    db.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?,?,?,?)",
               (snap, a.source, a.metric, a.value, a.url, now()))
    seal(db)
    print(f"recorded {a.source}.{a.metric} = {a.value} in snapshot {snap}")
    return 0


# --- the comparison -----------------------------------------------------------
def seal(db: sqlite3.Connection) -> None:
    """Fold the WAL back into the database file.

    The weekly run clones the repo, writes, and commits. An un-checkpointed WAL
    would leave the committed .db missing this week's rows, so the memory the
    whole tool exists for would silently reset. Not left to the caller.
    """
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def numeric(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def compute_diff(db: sqlite3.Connection, old: int, new: int) -> list[dict]:
    def load(s):
        return {(r[0], r[1]): r[2] for r in
                db.execute("SELECT source,metric,value FROM obs WHERE snapshot=?", (s,))}
    a, b = load(old), load(new)
    out = []
    for key in sorted(set(a) | set(b)):
        src, metric = key
        before, after = a.get(key), b.get(key)
        if before == after:
            continue
        na, nb = numeric(before), numeric(after)
        delta = pct = None
        if na is not None and nb is not None:
            delta = nb - na
            pct = (delta / na * 100.0) if na else None
        out.append({"source": src, "metric": metric, "before": before,
                    "after": after, "delta": delta, "pct": pct,
                    "kind": "appeared" if before is None else
                            "disappeared" if after is None else "changed"})
    return out


def two_snapshots(db, old, new):
    ids = [r[0] for r in db.execute("SELECT id FROM snapshots ORDER BY id DESC LIMIT 2")]
    if new is None:
        new = ids[0] if ids else None
    if old is None:
        old = ids[1] if len(ids) > 1 else None
    return old, new


def cmd_diff(a) -> int:
    db = connect(a.db)
    old, new = two_snapshots(db, a.old, a.new)
    if new is None:
        print("no snapshots yet", file=sys.stderr)
        return 2
    if old is None:
        n = db.execute("SELECT COUNT(*) FROM obs WHERE snapshot=?", (new,)).fetchone()[0]
        print(f"snapshot {new} is the first: {n} observations recorded, nothing to compare "
              f"against yet. Next week's run will produce a diff.")
        return 0
    rows = compute_diff(db, old, new)
    if a.json:
        print(json.dumps({"old": old, "new": new, "changes": rows}, indent=2))
        return 0
    ta = db.execute("SELECT taken_at FROM snapshots WHERE id=?", (old,)).fetchone()[0]
    tb = db.execute("SELECT taken_at FROM snapshots WHERE id=?", (new,)).fetchone()[0]
    head = f"snapshot {old} ({ta}) -> {new} ({tb})"
    if a.markdown:
        print(f"### Market watch — {head}\n")
        if not rows:
            print("Nothing changed on any watched source.")
            return 0
        print("| Source | Metric | Before | After | Change |")
        print("|---|---|---|---|---|")
        for r in rows:
            ch = (f"{r['delta']:+.0f}" + (f" ({r['pct']:+.1f}%)" if r["pct"] is not None else "")
                  ) if r["delta"] is not None else r["kind"]
            print(f"| `{r['source']}` | {r['metric']} | {r['before'] or '—'} | "
                  f"{r['after'] or '—'} | {ch} |")
        return 0
    print(head)
    if not rows:
        print("  nothing changed on any watched source")
        return 0
    for r in rows:
        ch = (f"{r['delta']:+g}" + (f" ({r['pct']:+.1f}%)" if r["pct"] is not None else "")
              ) if r["delta"] is not None else r["kind"]
        print(f"  {r['source']:<44} {r['metric']:<10} {str(r['before']):>12} -> "
              f"{str(r['after']):>12}  {ch}")
    return 0


def cmd_report(a) -> int:
    db = connect(a.db)
    n = db.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    snaps = db.execute("SELECT id,taken_at,kind FROM snapshots ORDER BY id DESC LIMIT 5").fetchall()
    print(f"sources watched: {n}")
    print("recent snapshots:")
    for sid, taken, kind in snaps:
        c = db.execute("SELECT COUNT(*) FROM obs WHERE snapshot=?", (sid,)).fetchone()[0]
        print(f"  {sid:>4}  {taken}  {kind:<7} {c} observations")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=DEFAULT_DB)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="load the watch list into the database")
    p.add_argument("--list", default=DEFAULT_LIST); p.set_defaults(fn=cmd_init)

    p = sub.add_parser("fetch", help="take a snapshot of the GitHub counters")
    p.set_defaults(fn=cmd_fetch)

    p = sub.add_parser("record", help="store an observation a human or agent researched")
    p.add_argument("--source", required=True); p.add_argument("--metric", required=True)
    p.add_argument("--value", required=True); p.add_argument("--url", default="")
    p.add_argument("--kind", default="researched"); p.add_argument("--snapshot", type=int)
    p.set_defaults(fn=cmd_record)

    p = sub.add_parser("diff", help="compare two snapshots (default: the last two)")
    p.add_argument("--old", type=int); p.add_argument("--new", type=int)
    p.add_argument("--json", action="store_true"); p.add_argument("--markdown", action="store_true")
    p.set_defaults(fn=cmd_diff)

    p = sub.add_parser("report", help="what is watched and when it was last measured")
    p.set_defaults(fn=cmd_report)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
