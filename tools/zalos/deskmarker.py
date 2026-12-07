#!/usr/bin/env python3
"""The serial-console marker that makes a graphical boot checkable.

A GUI has no external oracle. `systemctl is-active` says a service started;
it does not say a human can see anything. A test that asserts a window exists
is the presence-instead-of-behaviour trap with a compositor attached, and that
trap has caught this project four times in two days.

So the desktop earns an oracle the same way the text image already has one.
`tools/liveiso/verify.py` boots the ISO in QEMU and reads the serial console
for a fixed string. ZAL Desk prints ITS marker the same way, and the marker is
only printed when two things are both true:

  1. the window actually rendered a frame — Qt's `frameSwapped`, not
     `Component.onCompleted`, which fires on a component that has been built
     and never drawn; and
  2. the model it rendered held the seeded mission, named in the marker.

Condition 2 is the one that matters, and the council agreed on it: a marker
that prints on an empty model is a marker that prints on anything. So this
module refuses to produce one unless the data matches the seed, and says why.

The QML side calls `marker_for(db)` once, on the first `frameSwapped`, and
writes the result to the serial device. The refusal path is deliberately a
DIFFERENT string, never silence: a boot test that cannot tell "did not render"
from "rendered nothing" is a test with fewer states than its subject.

  python3 -I tools/zalos/deskmarker.py --db /tmp/x.sqlite
  python3 -I tools/zalos/deskmarker.py --db /tmp/x.sqlite --write /dev/ttyS0
  python3 -I tools/zalos/deskmarker.py --selftest
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

OK_PREFIX = "ZAL-DESK-RENDERED"
BAD_PREFIX = "ZAL-DESK-NO-DATA"

# The fields compared, read from one place by both the database check and the
# window check below. Two lists is how the first version of this file drifted.
_COMPARED = ("goal", "terminal_kind", "decision_status", "agents_spawned",
             "proposals", "stop_requested_at", "stop_confirmed")


def marker_for(db, rendered=True, shown=None):
    """The string to print, and whether it counts as success.

    `rendered` is passed by the caller from Qt's frameSwapped. It is an
    argument rather than something inferred here, because this module cannot
    see a screen and must not pretend to: the honest division is that Qt
    reports the frame and this reports the data.

    `shown` is what the WINDOW actually holds at the moment of that frame.
    It exists because the first version of this function read only the
    database, and the docstring above promised something the code did not do:
    an independent review handed the window an empty model, left the database
    untouched and healthy, and got the byte-identical success marker back --

        WINDOW SHOWED : {'missions': [], 'organs': [], 'summary': ''}
        MARKER SAID   : ZAL-DESK-RENDERED mission=deskseed...ff proposals=1

    That is the seventh defect class this project has found in its own
    instruments: a channel with fewer CAUSES than the result. The marker's
    cause was a database read; the result it claimed was a screen. So the
    identity and the count in the marker are now taken FROM `shown`, and the
    database is the cross-check rather than the source. When the two disagree
    the marker says which way, because "window and database disagree" is a
    real state of the system and collapsing it into either verdict loses it.

    `shown=None` means the caller had no window -- the command-line path,
    which checks the data a window WOULD show. It stays available because it
    is the cheap test, but it is named in the marker (`source=db-only`) so a
    boot log can never be mistaken for evidence that anything was drawn.
    """
    import deskdata
    import deskseed

    if not rendered:
        return f"{BAD_PREFIX} reason=no-frame", False

    v = deskdata.overview(db)
    if not v["db_exists"]:
        return f"{BAD_PREFIX} reason=db-missing db={os.path.basename(db)}", False
    if v["empty"]:
        return f"{BAD_PREFIX} reason=no-missions", False

    want = deskseed.EXPECTED
    m = next((x for x in v["mission_list"] if x["mission"] == want["mission"]), None)
    if m is None:
        return (f"{BAD_PREFIX} reason=seeded-mission-absent "
                f"saw={v['missions']}"), False

    # EVERY field EXPECTED publishes is compared, not a chosen four.
    #
    # This used to check mission, proposals, goal and integrity — four of the
    # nine keys — and an audit walked straight through the gap: a mission the
    # user had STOPPED, with no DECISION at all, zero agents spawned and a
    # recorded stop request, produced the byte-identical success marker. So
    # did a mission whose decision status was "catastrophic failure". The
    # point of publishing EXPECTED from one place was that three checks
    # reading three lists drift apart; reading five of nine keys is the same
    # drift inside one file.
    #
    # The comparison is generated from EXPECTED's own keys, so adding a field
    # there cannot leave this behind.
    for key in _COMPARED:
        if key not in want or key not in m:
            continue
        if m[key] != want[key]:
            return (f"{BAD_PREFIX} reason=wrong-{key.replace('_', '-')} "
                    f"want={want[key]!r} saw={m[key]!r}"), False
    if m["integrity"] != "ok":
        return f"{BAD_PREFIX} reason=integrity:{m['integrity']}", False
    # A second mission the desktop is known to be rendering wrongly is not a
    # clean screen, even when the seeded one is fine.
    if v["integrity_problems"]:
        return (f"{BAD_PREFIX} reason=other-mission-broken "
                f"{','.join(v['integrity_problems'][:3])}"), False

    if shown is None:
        return (f"{OK_PREFIX} mission={m['mission']} "
                f"proposals={m['proposals']} source=db-only"), True

    # From here the marker is a statement about the WINDOW, and every field in
    # it is read out of `shown`. The database above has already been checked,
    # so a disagreement found here is a disagreement between the screen and a
    # store that is known good -- which is exactly the failure the review
    # found and the only one the db-only path cannot see.
    # A QML `property var` comes back from PyQt as a dict on some versions and
    # as a QJSValue on others -- Debian trixie's is the second. The first real
    # KDE boot of this desk drew the window and then reported
    # `shown-not-a-model type=QJSValue`: the model was right, and unreadable.
    # Convert with Qt's own method, then hold the result to the same checks;
    # converting never makes a non-model acceptable.
    to_plain = getattr(shown, "toVariant", None)
    if callable(to_plain):
        shown = to_plain()
    if not isinstance(shown, dict):
        return (f"{BAD_PREFIX} reason=shown-not-a-model "
                f"type={type(shown).__name__}"), False
    rows = shown.get("missions")
    if not rows:
        return f"{BAD_PREFIX} reason=window-empty", False
    if not shown.get("organs"):
        return f"{BAD_PREFIX} reason=window-no-organs", False
    if not str(shown.get("summary") or "").strip():
        return f"{BAD_PREFIX} reason=window-no-summary", False

    on_screen = next((r for r in rows
                      if isinstance(r, dict) and r.get("mission") == want["mission"]),
                     None)
    if on_screen is None:
        return (f"{BAD_PREFIX} reason=window-missing-mission "
                f"saw={len(rows)}"), False

    # Same loop as the database check, same source of keys, different subject.
    # Writing it twice over two lists is what let the two drift apart in the
    # first place, so both read EXPECTED's own keys.
    for key in _COMPARED:
        if key not in want or key not in on_screen:
            continue
        if on_screen[key] != want[key]:
            return (f"{BAD_PREFIX} reason=window-wrong-{key.replace('_', '-')} "
                    f"want={want[key]!r} saw={on_screen[key]!r}"), False

    # And the disagreement itself, named in both directions.
    for key in _COMPARED:
        if key in m and key in on_screen and m[key] != on_screen[key]:
            return (f"{BAD_PREFIX} reason=window-db-disagree key={key} "
                    f"db={m[key]!r} window={on_screen[key]!r}"), False

    return (f"{OK_PREFIX} mission={on_screen['mission']} "
            f"proposals={on_screen['proposals']} source=window"), True


def selftest() -> int:
    import tempfile
    import sqlite3
    import deskseed
    ok = []

    def check(name, cond):
        ok.append(bool(cond)); print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    d = tempfile.mkdtemp()

    good = os.path.join(d, "seed.sqlite")
    deskseed.seed(good)
    s, won = marker_for(good)
    check("a seeded database produces the success marker", won)
    check("and the marker names the mission, so a reader can check it",
          deskseed.MISSION in s and s.startswith(OK_PREFIX))
    check("the marker matches what deskseed.EXPECTED publishes",
          s == deskseed.EXPECTED["marker_db"])
    check("and a database-only marker SAYS it saw no window",
          "source=db-only" in s)

    # --- the window. A review handed the window an empty model with a healthy
    # --- database and got the success marker back; these are that mutant.
    full = {"summary": "1 mission", "organs": [{"name": "x"}],
            "missions": [dict(deskseed.EXPECTED, mission=deskseed.MISSION)]}
    s, won = marker_for(good, shown=full)
    check("a window holding the seeded mission produces the success marker", won)
    check("and that marker is the one the boot test looks for",
          s == deskseed.EXPECTED["marker_window"])

    s, won = marker_for(good, shown={"summary": "", "organs": [], "missions": []})
    check("AN EMPTY WINDOW with a healthy database is REFUSED",
          not won and "window-empty" in s)

    s, won = marker_for(good, shown=dict(full, organs=[]))
    check("a window with no organs is refused", not won and "window-no-organs" in s)
    s, won = marker_for(good, shown=dict(full, summary="   "))
    check("a window with a blank summary is refused",
          not won and "window-no-summary" in s)
    s, won = marker_for(good, shown=dict(full, missions=[{"mission": "other"}]))
    check("a window showing a DIFFERENT mission is refused",
          not won and "window-missing-mission" in s)
    s, won = marker_for(good, shown=dict(
        full, missions=[dict(deskseed.EXPECTED, mission=deskseed.MISSION,
                             proposals=0)]))
    check("a window disagreeing with a healthy database is refused, both shown",
          not won and "proposals" in s and "0" in s)
    s, won = marker_for(good, shown="rendered")
    check("a non-model handed in as the window is refused, not accepted",
          not won and "shown-not-a-model" in s)
    s, won = marker_for(good, rendered=False, shown=full)
    check("no frame still beats a perfect model", not won and "no-frame" in s)

    # The first real KDE boot of this desk (2026-12-07, CI run 47718651534)
    # came up, drew the window, and the marker said
    #     ZAL-DESK-NO-DATA reason=shown-not-a-model type=QJSValue
    # Debian trixie's PyQt6 hands a QML `property var` back as a QJSValue;
    # the pip PyQt6 these tests were first run against hands back a dict. The
    # window held the right model -- the marker could not read it. A stand-in
    # with QJSValue's own conversion method, so no Qt is needed to test it.
    class _JSValue:
        def __init__(self, v): self._v = v
        def toVariant(self): return self._v
    s, won = marker_for(good, shown=_JSValue(full))
    check(f"a window model that arrives as a QJSValue is converted and read ({s[:60]})",
          won and s.startswith(OK_PREFIX) and "source=window" in s)
    s, won = marker_for(good, shown=_JSValue("rendered"))
    check("and converting does not make a non-model acceptable",
          not won and "shown-not-a-model" in s)
    s, won = marker_for(good, shown=_JSValue(dict(full, missions=[])))
    check("and a converted model is held to every check a dict is",
          not won and s.startswith(BAD_PREFIX))

    # --- the negative controls. These are the point of the module. ---
    s, won = marker_for(good, rendered=False)
    check("no frame means no success marker", not won and "no-frame" in s)
    check("and a refusal is a string, not silence", s.startswith(BAD_PREFIX))

    empty = os.path.join(d, "empty.sqlite")
    sqlite3.connect(empty).execute(
        "CREATE TABLE messages(id TEXT PRIMARY KEY, mission TEXT, data TEXT)")
    s, won = marker_for(empty)
    check("an EMPTY database never produces the success marker",
          not won and "no-missions" in s)

    s, won = marker_for(os.path.join(d, "absent.sqlite"))
    check("a missing database is refused, and named as missing",
          not won and "db-missing" in s)

    other = os.path.join(d, "other.sqlite")
    import zal
    zal.run("some unrelated goal", zal.Memory(other), zal.Model("demo"),
            agents=1, workers=1)
    s, won = marker_for(other)
    check("a DIFFERENT mission does not satisfy the seeded marker",
          not won and "seeded-mission-absent" in s)

    corrupt = os.path.join(d, "corrupt.sqlite")
    deskseed.seed(corrupt, corrupt=True)
    s, won = marker_for(corrupt)
    check("a corrupt row does not break a seed that is otherwise intact", won)

    # a seed with a message removed: the count check must notice
    short = os.path.join(d, "short.sqlite")
    deskseed.seed(short)
    con = sqlite3.connect(short)
    with con:
        con.execute("DELETE FROM messages WHERE data LIKE '%PROPOSE%'")
    con.close()
    s, won = marker_for(short)
    check("a seed missing its proposal is refused, with both numbers shown",
          not won and "wrong-proposals" in s and "want=1" in s and "saw=0" in s)

    # Every field EXPECTED publishes must be compared, not a chosen few. An
    # audit got the byte-identical success marker out of a mission the user had
    # STOPPED, because terminal_kind was never read.
    import json as _j
    stopped = os.path.join(d, "stopped.sqlite")
    deskseed.seed(stopped)
    con = sqlite3.connect(stopped)
    with con:
        con.execute("DELETE FROM messages WHERE data LIKE '%DECISION%'")
        con.execute("INSERT INTO messages VALUES(?,?,?)",
                    ("stop0", deskseed.MISSION,
                     _j.dumps({"version": "1.0", "id": "stop0",
                               "mission": deskseed.MISSION, "sender": "ZAL",
                               "recipient": "SIMORGH", "kind": "STOP",
                               "body": {"status": "stopped", "completed": 0},
                               "evidence": []})))
    con.close()
    s, won = marker_for(stopped)
    check("a mission the user STOPPED does not produce the success marker",
          not won and "terminal-kind" in s)

    covered = {"mission", "goal", "terminal_kind", "decision_status",
               "agents_spawned", "proposals", "stop_requested_at",
               "stop_confirmed", "integrity"}
    # Published marker STRINGS are not mission fields, so they are exempt --
    # but by prefix, not by name: listing them one by one is how an exemption
    # list quietly becomes a place to park a field nothing compares. Adding a
    # real field to EXPECTED still fails this check until something reads it.
    markers = {k for k in deskseed.EXPECTED if k.startswith("marker")}
    check("EXPECTED publishes the window marker the boot test greps for",
          "marker_window" in markers
          and deskseed.EXPECTED["marker_window"].endswith("source=window"))
    unchecked = (set(deskseed.EXPECTED) - covered - markers
                 - {"agent", "evidence"})
    check(f"no EXPECTED key is left uncompared (uncovered: {unchecked or 'none'})",
          not unchecked)

    print()
    good_n = sum(ok)
    print(f"{good_n}/{len(ok)} marker properties verified")
    return 0 if good_n == len(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default="/var/lib/zal/anushe.sqlite")
    ap.add_argument("--write", help="also append the marker to this device or file")
    ap.add_argument("--no-frame", action="store_true",
                    help="report that no frame was rendered")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    s, won = marker_for(a.db, rendered=not a.no_frame)
    print(s)
    if a.write:
        try:
            with open(a.write, "a", encoding="utf-8") as fh:
                fh.write(s + "\n")
        except OSError as e:
            print(f"{BAD_PREFIX} reason=write-failed:{type(e).__name__}",
                  file=sys.stderr)
            return 1
    return 0 if won else 1


if __name__ == "__main__":
    sys.exit(main())
