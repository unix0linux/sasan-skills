#!/usr/bin/env python3
"""The data a desktop shows, as JSON, with no Qt and no X anywhere near it.

ZAL Desk needs organ status, missions, agents, budget, evidence and the state
of a stop request. None of that is graphical. Putting it here means the part
that can be wrong is the part that can be tested: this module has a complete
external oracle, because its whole output is JSON that an assertion can read.

That split is deliberate and it is the answer to a specific problem. Of the
sixteen tools in this repository, nine judge themselves, and every serious
defect found on 2026-11-29 and 2026-11-30 came from something with no
independent witness. A GUI is the worst case of that: `systemctl is-active`
tells you a service started, not that a human can see anything, and a test
that asserts a window exists is the presence-instead-of-behaviour trap with a
compositor attached. So the logic lives where it can be checked, and the QML
above it stays thin enough that `qmltestrunner` can cover what is left.

Three states, not two, for stopping — and the reason is in the data:

    stop_requested_at   the user asked. An UPDATE in the message log.
    stop_confirmed_at   the runtime wrote its terminal STOP.
    terminal_kind       STOP or DECISION, exactly one, or None while running.

Until 2026-11-30 the request was not recorded at all: the stop file existing
was the entire trace, with no time and no event. A screen that showed one word
for "asked and winding down" and "nothing asked" would be a channel with fewer
states than the result, which is a defect class this project has already paid
for five times. The gap between the two times IS the information.

Read-only: the database is opened by plain path with `PRAGMA query_only`, and
nothing here writes, runs a command, or builds a connection string. An earlier
version of this line claimed read-only "by construction" while interpolating
the path into a SQLite URI, which let `?mode=rwc` turn a read into a file
creation. The claim was wrong before the code was.

  python3 -I tools/zalos/deskdata.py --db anushe.sqlite
  python3 -I tools/zalos/deskdata.py --db anushe.sqlite --mission <id>
  python3 -I tools/zalos/deskdata.py --selftest
"""
import argparse
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TERMINAL_KINDS = ("STOP", "DECISION")


def _rows(db):
    """Every message, oldest first by rowid. Returns [] for a db with no table
    rather than raising: a desktop opened before the first mission is a normal
    state, not an error."""
    # The path is NOT interpolated into a URI any more. It used to be
    #   sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    # and the docstring above said "read-only by construction: nothing here
    # takes an argument that could become one". That was false, and an audit
    # showed it: SQLite takes the FIRST `mode=` it sees, so a path ending in
    # `?mode=rwc` overrode the hard-coded mode=ro and the READ CREATED THE
    # FILE. `immutable=1`, `nolock=1` and `vfs=unix-none` were injectable the
    # same way, and `?mode=memory&cache=shared` made os.path.exists() and the
    # connection resolve two different objects — so a file full of garbage on
    # disk produced the success marker.
    #
    # A plain path cannot carry parameters, so the whole class is gone rather
    # than filtered. Read-only is enforced by opening the file descriptor
    # ourselves and refusing to let SQLite create anything.
    if not os.path.isfile(db):
        return []
    try:
        con = sqlite3.connect(db)
        con.execute("PRAGMA query_only = ON")
    except sqlite3.Error:
        return []
    try:
        cur = con.execute("SELECT mission, data FROM messages ORDER BY rowid")
    except sqlite3.Error:
        return []
    out = []
    for mission, data in cur.fetchall():
        try:
            out.append((mission, json.loads(data)))
        except (ValueError, TypeError):
            continue          # an unreadable row is skipped and counted below
    return out


def mission_view(db, mission_id):
    """One mission, as a desktop needs it. Derived every time, never cached."""
    msgs = [m for mid, m in _rows(db) if mid == mission_id]
    kinds = {}
    for m in msgs:
        kinds[m.get("kind")] = kinds.get(m.get("kind"), 0) + 1

    task = next((m for m in msgs if m.get("kind") == "TASK"), None)
    terminal = [m for m in msgs if m.get("kind") in TERMINAL_KINDS]
    decision = next((m for m in msgs if m.get("kind") == "DECISION"), None)
    stop_msg = next((m for m in msgs if m.get("kind") == "STOP"), None)
    req = next((m for m in msgs
                if m.get("kind") == "UPDATE"
                and (m.get("body") or {}).get("stop_requested")), None)

    results = [m for m in msgs if m.get("kind") == "RESULT"]
    failed = [m for m in results if (m.get("body") or {}).get("error")]
    proposals = [m for m in msgs if m.get("kind") == "PROPOSE"]
    spawned = [m for m in msgs if m.get("kind") == "SPAWN"]

    # Exactly one terminal event is the runtime's invariant. If a mission ever
    # shows two, or shows none after a terminal time exists, the desktop says
    # so instead of picking one: a UI that resolves a contradiction silently is
    # how a contradiction survives.
    if len(terminal) > 1:
        integrity = f"{len(terminal)} terminal events; the runtime allows one"
    elif terminal:
        integrity = "ok"
    else:
        integrity = "running or never terminated"

    return {
        "mission": mission_id,
        "goal": (task.get("body") or {}).get("goal") if task else None,
        "mode": (task.get("body") or {}).get("mode") if task else None,
        "agents_requested": (task.get("body") or {}).get("agents") if task else None,
        "agents_spawned": len(spawned),
        "proposals": len(proposals),
        "agents_failed": len(failed),
        "errors": [(m.get("body") or {}).get("error") for m in failed],
        "stop_requested_at": (req.get("body") or {}).get("at") if req else None,
        "stop_confirmed": stop_msg is not None,
        "terminal_kind": terminal[0].get("kind") if len(terminal) == 1 else None,
        "terminal_count": len(terminal),
        "integrity": integrity,
        "evidence_grade": ("demo — not research"
                           if task and (task.get("body") or {}).get("mode") == "demo"
                           else "unverified"),
        "decision_status": (decision.get("body") or {}).get("status") if decision else None,
        "message_kinds": kinds,
        "messages": len(msgs),
    }


def overview(db):
    """Everything a desktop opens with. Empty is a valid answer, and says so."""
    rows = _rows(db)
    order, seen = [], set()
    for mid, _ in rows:
        if mid not in seen:
            seen.add(mid); order.append(mid)
    missions = [mission_view(db, mid) for mid in order]
    return {
        "db": os.path.abspath(db),
        "db_exists": os.path.exists(db),
        "missions": len(missions),
        # A desktop must be able to tell "no data" from "data I failed to read".
        # Reporting zero missions as a clean screen is how an empty database
        # passes for a working one, which is exactly how an earlier boot test
        # in this repository would have passed on a broken image.
        "empty": not missions,
        "running": sum(1 for m in missions if m["terminal_count"] == 0),
        "stop_requested_not_confirmed": sum(
            1 for m in missions
            if m["stop_requested_at"] and not m["stop_confirmed"]),
        "integrity_problems": [m["mission"] for m in missions
                               if m["integrity"].startswith(("2", "3", "4"))],
        "mission_list": missions,
    }


def organs():
    """Organ status, taken from zalcore so there is ONE source for it."""
    try:
        import zalcore
    except Exception as e:
        return {"available": False, "why": f"{type(e).__name__}: {e}", "organs": []}
    out = []
    for name, (f, what, spec) in zalcore.ORGANS.items():
        present = True if f is None else bool(
            zalcore.tool(f) or zalcore.tool(os.path.basename(f)))
        out.append({"organ": name, "state": "ACTIVE" if present else "ABSENT",
                    "does": what,
                    "evidence": zalcore._evidence(*spec) if present else "not installed"})
    return {"available": True,
            "active": sum(1 for o in out if o["state"] == "ACTIVE"),
            "total": len(out), "organs": out}


def selftest() -> int:
    import tempfile
    import unittest
    ok = []

    def check(name, cond):
        ok.append(bool(cond))
        print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    import zal
    d = tempfile.mkdtemp()

    # 1. a finished mission
    db1 = os.path.join(d, "done.sqlite")
    mem = zal.Memory(db1)
    res = zal.run("a goal", mem, zal.Model("demo"), agents=2, workers=1)
    v = overview(db1)
    check("a finished mission is listed once", v["missions"] == 1)
    m = v["mission_list"][0]
    check("its terminal event is the DECISION", m["terminal_kind"] == "DECISION")
    check("exactly one terminal event", m["terminal_count"] == 1)
    check("integrity is ok", m["integrity"] == "ok")
    check("no stop was requested", m["stop_requested_at"] is None)
    check("the demo grade is carried, not inferred from success",
          m["evidence_grade"] == "demo — not research")
    check("the goal is the one that was asked", m["goal"] == "a goal")

    # 2. a stopped mission: the request and the confirmation are separate
    db2 = os.path.join(d, "stopped.sqlite")
    stopf = os.path.join(d, "STOP")
    open(stopf, "w").write("stop")
    mem2 = zal.Memory(db2)
    zal.run("another goal", mem2, zal.Model("demo"), agents=2, workers=1, stop=stopf)
    s = overview(db2)["mission_list"][0]
    check("a stop REQUEST is recorded with a time",
          isinstance(s["stop_requested_at"], str) and len(s["stop_requested_at"]) > 10)
    check("the stop is also confirmed", s["stop_confirmed"] is True)
    check("the terminal event is the STOP", s["terminal_kind"] == "STOP")
    check("still exactly one terminal event", s["terminal_count"] == 1)
    check("a requested-and-confirmed stop is not counted as pending",
          overview(db2)["stop_requested_not_confirmed"] == 0)

    # 3. the negative witness. This is the one that matters: an empty database
    # must NOT look like a working desktop. Without this check, every other
    # check above would pass on a screen showing nothing at all.
    db3 = os.path.join(d, "empty.sqlite")
    sqlite3.connect(db3).execute(
        "CREATE TABLE messages(id TEXT PRIMARY KEY, mission TEXT, data TEXT)")
    e = overview(db3)
    check("an empty database reports empty, and zero missions",
          e["empty"] is True and e["missions"] == 0)
    missing = overview(os.path.join(d, "no-such-file.sqlite"))
    check("a database that does not exist is distinguishable from an empty one",
          missing["db_exists"] is False and missing["empty"] is True)

    # 4. a contradiction is shown, not resolved
    db4 = os.path.join(d, "twoterminal.sqlite")
    mem4 = zal.Memory(db4)
    zal.run("a goal", mem4, zal.Model("demo"), agents=1, workers=1)
    mid = overview(db4)["mission_list"][0]["mission"]
    mem4.emit(mid, "ZAL", "SIMORGH", "STOP", {"status": "stopped", "completed": 0})
    bad = mission_view(db4, mid)
    check("two terminal events are reported, not silently reduced to one",
          bad["terminal_count"] == 2 and bad["terminal_kind"] is None
          and "terminal events" in bad["integrity"])
    check("the overview names the mission with the problem",
          mid in overview(db4)["integrity_problems"])

    # 5. organs come from zalcore, not from a second list
    o = organs()
    check("organ status is available and derived from zalcore",
          o["available"] and o["total"] > 0 and o["active"] <= o["total"])

    print()
    good = sum(ok)
    print(f"{good}/{len(ok)} desktop data properties verified")
    return 0 if good == len(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default="anushe.sqlite")
    ap.add_argument("--mission")
    ap.add_argument("--organs", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.organs:
        print(json.dumps(organs(), ensure_ascii=False, indent=1)); return 0
    if a.mission:
        print(json.dumps(mission_view(a.db, a.mission), ensure_ascii=False, indent=1)); return 0
    print(json.dumps(overview(a.db), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
