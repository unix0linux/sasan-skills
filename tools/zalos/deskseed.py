#!/usr/bin/env python3
"""Seed a database with ONE known mission, so a desktop can be held to it.

The council's acceptance test needs a fixed target: seed a mission before
boot, then check that the window shows that mission's name, an agent's name, a
status and one piece of evidence. A test against whatever happens to be in the
database proves nothing, because there is no expected value to compare with.

Everything here is deterministic. The mission id is fixed, not a uuid, so a
serial-console marker can name it and a reader can check the name rather than
trusting that something loaded.

  python3 -I tools/zalos/deskseed.py --db /tmp/x.sqlite
  python3 -I tools/zalos/deskseed.py --db /tmp/x.sqlite --corrupt
  python3 -I tools/zalos/deskseed.py --expected        # what the UI must show
  python3 -I tools/zalos/deskseed.py --selftest

`--corrupt` writes a row whose data is not JSON. It exists because the
acceptance test needs a NEGATIVE control: a desktop that renders a frame on
unreadable input and still reports success is a desktop that will report
success on anything, and that is the defect this whole exercise is about.
"""
import argparse
import json
import os
import sqlite3
import sys

MISSION = "deskseed0000000000000000000000ff"
GOAL = "Verify that the desktop shows a seeded mission"
AGENT = "agent-0001"
EVIDENCE = "seed:known-mission"
CLAIM = "the desktop displays what the runtime recorded"

# What the window must show. One source for the seeder, the QML test and the
# boot assertion: three checks reading three different hard-coded lists is how
# they drift apart and all keep passing.
EXPECTED = {
    "mission": MISSION,
    "goal": GOAL,
    "agent": AGENT,
    "evidence": EVIDENCE,
    "terminal_kind": "DECISION",
    "decision_status": "unverified",
    "agents_spawned": 1,
    "proposals": 1,
    "stop_requested_at": None,
    "stop_confirmed": False,
    # Two markers, because there are two claims and they are not the same
    # one. `marker_window` is the only string that says a person could have
    # seen the mission; `marker_db` says the data a window WOULD show is
    # right, which is the cheap check and must never be read as the other.
    # The boot test looks for marker_window.
    "marker": f"ZAL-DESK-RENDERED mission={MISSION} proposals=1 source=window",
    "marker_window": f"ZAL-DESK-RENDERED mission={MISSION} proposals=1 source=window",
    "marker_db": f"ZAL-DESK-RENDERED mission={MISSION} proposals=1 source=db-only",
}

_MSGS = [
    ("ZAL", "SIMORGH", "TASK",
     {"goal": GOAL, "agents": 1, "workers": 1, "mode": "seed"}, []),
    ("ZAL", AGENT, "SPAWN", {"role": "seeded worker", "budget": 1}, []),
    (AGENT, "SIMORGH", "PROPOSE", {"claim": CLAIM}, []),
    ("DAD", "SIMORGH", "CHALLENGE", {"critique": "no critique; this is a seed"},
     [EVIDENCE]),
    ("AHURA", "ZAL", "DECISION",
     {"status": "unverified", "result": "seeded result", "reviewed_proposals": 1},
     [EVIDENCE, "proposals"]),
]


def seed(db, corrupt=False):
    if os.path.exists(db):
        os.unlink(db)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE IF NOT EXISTS messages"
                "(id TEXT PRIMARY KEY, mission TEXT, data TEXT)")
    # The ledger shares the file; create its table so a reader does not have to
    # care which tool opened it first.
    con.execute("CREATE TABLE IF NOT EXISTS predictions("
                "id TEXT PRIMARY KEY, mission TEXT, agent TEXT, claim TEXT,"
                "p REAL NOT NULL, due TEXT, created TEXT, evidence TEXT,"
                "outcome INTEGER, resolved TEXT, note TEXT)")
    with con:
        for i, (snd, rcp, kind, body, ev) in enumerate(_MSGS):
            msg = {"version": "1.0", "id": f"seed{i:04d}", "mission": MISSION,
                   "sender": snd, "recipient": rcp, "kind": kind,
                   "body": body, "evidence": ev}
            con.execute("INSERT INTO messages VALUES (?,?,?)",
                        (msg["id"], MISSION, json.dumps(msg, ensure_ascii=False)))
        if corrupt:
            con.execute("INSERT INTO messages VALUES (?,?,?)",
                        ("corrupt0", MISSION, "{this is not json"))
    con.close()
    return MISSION


def selftest() -> int:
    import tempfile
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import deskdata
    ok = []

    def check(name, cond):
        ok.append(bool(cond)); print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    d = tempfile.mkdtemp()
    db = os.path.join(d, "seed.sqlite")
    seed(db)
    v = deskdata.overview(db)
    check("exactly one mission is seeded", v["missions"] == 1)
    m = v["mission_list"][0]
    for key in ("mission", "goal", "terminal_kind", "decision_status",
                "agents_spawned", "proposals", "stop_requested_at",
                "stop_confirmed"):
        check(f"the seeded {key} is what EXPECTED says", m[key] == EXPECTED[key])
    check("the seed is not mistaken for a demo run",
          m["evidence_grade"] == "unverified")
    check("integrity is ok on a clean seed", m["integrity"] == "ok")
    check("a seed is reproducible: the same id every time",
          seed(os.path.join(d, "again.sqlite")) == MISSION)

    # the negative control the council asked for
    cdb = os.path.join(d, "corrupt.sqlite")
    seed(cdb, corrupt=True)
    cv = deskdata.overview(cdb)
    check("a corrupt row does not stop the readable ones being read",
          cv["missions"] == 1)
    cm = cv["mission_list"][0]
    check("and the corrupt row is not counted as a message",
          cm["messages"] == len(_MSGS))
    check("a corrupt seed still must not look like a different mission",
          cm["mission"] == MISSION)

    print()
    good = sum(ok)
    print(f"{good}/{len(ok)} seed properties verified")
    return 0 if good == len(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db")
    ap.add_argument("--corrupt", action="store_true")
    ap.add_argument("--expected", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.expected:
        print(json.dumps(EXPECTED, ensure_ascii=False, indent=1)); return 0
    if not a.db:
        ap.error("--db is required unless --expected or --selftest")
    print(seed(a.db, a.corrupt))
    return 0


if __name__ == "__main__":
    sys.exit(main())
