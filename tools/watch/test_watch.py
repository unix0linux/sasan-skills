#!/usr/bin/env python3
"""Tests for watch.py. Run: python3 -I tools/watch/test_watch.py

The diff is the whole product, so most of these attack the diff: a first
snapshot must not pretend to be a comparison, a vanished source must be louder
than a changed number, and a value that is not a number must not be subtracted.
"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import watch  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def snap(db, obs, kind="fetch"):
    sid = db.execute("INSERT INTO snapshots(taken_at,kind) VALUES(?,?)",
                     (watch.now(), kind)).lastrowid
    for src, metric, val in obs:
        db.execute("INSERT OR REPLACE INTO obs VALUES(?,?,?,?,?,?)",
                   (sid, src, metric, val, "", watch.now()))
    db.commit()
    return sid


def main():
    print("watch.py")

    # --- the watch-list parser ------------------------------------------------
    text = ("# comment\n"
            "- id: a\n  kind: github_repo\n  ref: owner/a\n  note: first # trailing\n"
            "\n"
            "- id: b\n  kind: researched\n  ref: b\n")
    items = watch.parse_list(text)
    check("parses two sources from the list", len(items) == 2, repr(items))
    check("keeps nested keys with their source",
          items[0].get("ref") == "owner/a" and items[1].get("kind") == "researched", repr(items))
    check("strips a trailing comment from a value",
          items[0].get("note") == "first", repr(items[0].get("note")))
    check("ignores comments and blank lines",
          all("#" not in i["id"] for i in items))

    with tempfile.TemporaryDirectory() as td:
        dbp = os.path.join(td, "sub", "w.db")
        db = watch.connect(dbp)
        check("creates its own directory", os.path.exists(dbp))

        # --- a first snapshot is not a comparison ----------------------------
        s1 = snap(db, [("x", "stars", "100"), ("x", "present", "yes")])
        old, new = watch.two_snapshots(db, None, None)
        check("first run has no predecessor to diff against", old is None and new == s1,
              f"old={old} new={new}")

        # --- the ordinary case -----------------------------------------------
        s2 = snap(db, [("x", "stars", "150"), ("x", "present", "yes")])
        old, new = watch.two_snapshots(db, None, None)
        check("picks the two most recent snapshots", (old, new) == (s1, s2), f"{old},{new}")
        d = watch.compute_diff(db, s1, s2)
        check("reports exactly the metric that moved", len(d) == 1 and d[0]["metric"] == "stars", repr(d))
        check("computes the delta", d[0]["delta"] == 50.0, repr(d[0]))
        check("computes the percentage", abs(d[0]["pct"] - 50.0) < 1e-9, repr(d[0]["pct"]))
        check("leaves unchanged metrics out of the report",
              all(r["metric"] != "present" for r in d))

        # --- a source that goes away -----------------------------------------
        s3 = snap(db, [("x", "stars", "150"), ("x", "present", "no")])
        d = watch.compute_diff(db, s2, s3)
        check("a source that vanished is reported",
              any(r["metric"] == "present" and r["after"] == "no" for r in d), repr(d))

        # --- a new source appearing ------------------------------------------
        s4 = snap(db, [("x", "stars", "150"), ("x", "present", "no"), ("y", "stars", "7")])
        d = watch.compute_diff(db, s3, s4)
        y = [r for r in d if r["source"] == "y"]
        check("a newly watched source is marked as appeared",
              len(y) == 1 and y[0]["kind"] == "appeared" and y[0]["delta"] is None, repr(y))

        # --- non-numeric values must not be subtracted ------------------------
        s5 = snap(db, [("y", "last_push", "2026-11-01T00:00:00Z")])
        s6 = snap(db, [("y", "last_push", "2026-11-28T00:00:00Z")])
        d = watch.compute_diff(db, s5, s6)
        check("a timestamp change is reported without arithmetic",
              len(d) == 1 and d[0]["delta"] is None and d[0]["kind"] == "changed", repr(d))

        # --- a star count that falls ------------------------------------------
        s7 = snap(db, [("y", "stars", "100")])
        s8 = snap(db, [("y", "stars", "90")])
        d = [r for r in watch.compute_diff(db, s7, s8) if r["metric"] == "stars"]
        check("a fall is reported as negative, not as absolute movement",
              d and d[0]["delta"] == -10.0 and d[0]["pct"] < 0, repr(d))

        # --- division by a zero baseline --------------------------------------
        s9 = snap(db, [("z", "stars", "0")])
        s10 = snap(db, [("z", "stars", "5")])
        d = [r for r in watch.compute_diff(db, s9, s10) if r["source"] == "z"]
        check("growth from zero does not divide by zero",
              d and d[0]["delta"] == 5.0 and d[0]["pct"] is None, repr(d))

        # --- the CLI paths ----------------------------------------------------
        lst = os.path.join(td, "l.yaml")
        with open(lst, "w", encoding="utf-8") as fh:
            fh.write("- id: a\n  kind: github_repo\n  ref: owner/a\n")
        rc = watch.main(["--db", dbp, "init", "--list", lst])
        check("init exits 0", rc == 0)
        rc2 = watch.main(["--db", dbp, "init", "--list", lst])
        n = db.execute("SELECT COUNT(*) FROM sources WHERE id='a'").fetchone()[0]
        check("init run twice does not duplicate a source", rc2 == 0 and n == 1, f"n={n}")

        rc = watch.main(["--db", dbp, "record", "--source", "market-signals",
                         "--metric", "new_entrants", "--value", "2",
                         "--url", "https://example.org/x"])
        check("record exits 0 and invents its source if needed", rc == 0)
        got = db.execute("SELECT value,url FROM obs WHERE source='market-signals'").fetchone()
        check("record keeps the URL it was given",
              got and got[0] == "2" and got[1] == "https://example.org/x", repr(got))

        check("diff exits 0", watch.main(["--db", dbp, "diff"]) == 0)
        check("diff --markdown exits 0", watch.main(["--db", dbp, "diff", "--markdown"]) == 0)
        check("diff --json exits 0", watch.main(["--db", dbp, "diff", "--json"]) == 0)
        check("report exits 0", watch.main(["--db", dbp, "report"]) == 0)

        empty = os.path.join(td, "e.db")
        check("diff on an empty database fails loudly",
              watch.main(["--db", empty, "diff"]) == 2)

    print()
    if FAILS:
        print(f"{len(FAILS)} failed: " + ", ".join(FAILS))
        return 1
    print("all watch.py checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
