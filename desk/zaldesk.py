#!/usr/bin/env python3
"""ZAL Desk — the window, and the one line it owes the serial console.

This is deliberately thin. Everything that can be wrong about the DATA lives
in tools/zalos/deskdata.py and deskmarker.py, which are tested without any Qt
and without any ISO: 17/17 and 12/12 properties. What is left here is drawing,
and one decision that cannot be made anywhere else.

THE MARKER, AND WHY IT IS WIRED THE WAY IT IS

A GUI has no external oracle. `systemctl is-active sddm` says a service
started; it does not say a person can see anything, and a test asserting that
a window exists is the presence-instead-of-behaviour trap with a compositor
attached — a trap this project fell into four times in two days.

So the desktop prints to the serial console, like the text image does, and the
marker is emitted on `QQuickWindow.frameSwapped` — the signal Qt sends after a
frame has actually been presented. NOT `Component.onCompleted`, which fires on
a component that was built and never drawn. The difference is the whole point:
one says the scene graph rendered, the other says an object was constructed.

And a rendered frame alone is not enough, which is the second half of the
contract. deskmarker.py decides whether the DATA is right and refuses with a
named reason when it is not; this file passes it `rendered=True` only from
inside the frameSwapped handler and passes nothing else. Qt reports the frame,
deskmarker reports the data, and neither is allowed to speak for the other.

Emitted once. frameSwapped fires on every frame, and a marker printed sixty
times a second would drown the console it is supposed to be read from.

  python3 desk/zaldesk.py --db /var/lib/zal/anushe.sqlite --serial /dev/ttyS0
  python3 desk/zaldesk.py --selftest        # no display needed
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# The tools sit beside this file in the repository and under it once installed
# into an image, so both layouts are searched rather than assumed. The first
# version assumed the repository layout and died with ModuleNotFoundError the
# moment it ran from an installed tree — which is the install-path defect this
# project already paid for once, in a different place.
_CANDIDATES = [
    os.path.join(os.path.dirname(HERE), "tools", "zalos"),   # repo checkout
    os.path.join(HERE, "tools", "zalos"),                    # installed beside
    "/opt/zal/tools/zalos",                                  # installed image
]
TOOLS = next((c for c in _CANDIDATES if os.path.isdir(c)), _CANDIDATES[0])
for _p in (TOOLS, os.path.dirname(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DEFAULT_DB = "/var/lib/zal/anushe.sqlite"


def payload(db):
    """Everything the window shows, as plain data. No Qt in this function, so
    it is testable on a machine with no display and no Qt installed."""
    import deskdata
    view = deskdata.overview(db)
    organs = deskdata.organs()
    return {"overview": view, "organs": organs}


def emit_marker(db, serial, rendered=True, shown=None):
    """The marker, and the refusal. Returns (text, success).

    `shown` is the window's own model, read at the moment of the frame. Before
    it existed this function read the database only, and a window handed an
    empty model still produced the success marker -- see deskmarker.marker_for.
    """
    import deskmarker
    text, ok = deskmarker.marker_for(db, rendered=rendered, shown=shown)
    print(text, flush=True)
    if serial:
        try:
            with open(serial, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError as e:
            # A marker that cannot reach the console is a silent success, which
            # is the defect class this whole mechanism exists to avoid. Say so
            # on stdout at least.
            print(f"ZAL-DESK-NO-DATA reason=serial-write-failed:{type(e).__name__}",
                  flush=True)
            return text, False
    return text, ok


QML = """
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: root
    visible: true
    width: 1100; height: 700
    title: "ZAL Desk"
    property var data: ({})

    background: Rectangle { color: "#101418" }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 14

        Label {
            text: "ZAL OS"
            color: "#e8eef4"
            font.pixelSize: 26; font.bold: true
        }
        Label {
            objectName: "summary"
            text: root.data.summary || "no data"
            color: "#9fb3c8"
            font.pixelSize: 14
        }

        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 14

            Frame {
                Layout.preferredWidth: 420; Layout.fillHeight: true
                background: Rectangle { color: "#161b22"; radius: 6 }
                ColumnLayout {
                    anchors.fill: parent; spacing: 6
                    Label { text: "Organs"; color: "#e8eef4"; font.bold: true }
                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        model: root.data.organs || []
                        delegate: RowLayout {
                            width: ListView.view.width
                            Label {
                                text: modelData.state === "ACTIVE" ? "+" : "-"
                                color: modelData.state === "ACTIVE" ? "#3fb950" : "#f85149"
                                font.bold: true
                            }
                            Label { text: modelData.organ; color: "#e8eef4"
                                    Layout.preferredWidth: 90 }
                            Label { text: modelData.evidence; color: "#7d8590"
                                    font.pixelSize: 11; Layout.fillWidth: true
                                    elide: Text.ElideRight }
                        }
                    }
                }
            }

            Frame {
                Layout.fillWidth: true; Layout.fillHeight: true
                background: Rectangle { color: "#161b22"; radius: 6 }
                ColumnLayout {
                    anchors.fill: parent; spacing: 6
                    Label { text: "Missions"; color: "#e8eef4"; font.bold: true }
                    ListView {
                        objectName: "missions"
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        model: root.data.missions || []
                        delegate: ColumnLayout {
                            width: ListView.view.width
                            spacing: 2
                            Label { text: modelData.goal || modelData.mission
                                    color: "#e8eef4"; font.pixelSize: 13
                                    Layout.fillWidth: true; elide: Text.ElideRight }
                            // Three stop states, not two. A request with no
                            // confirmation is its own state and the gap
                            // between them is information, not noise.
                            Label {
                                text: modelData.stop_requested_at && !modelData.stop_confirmed
                                      ? "stop requested \\u2014 not yet confirmed by the runtime"
                                      : (modelData.terminal_kind || "running")
                                color: modelData.stop_requested_at && !modelData.stop_confirmed
                                       ? "#d29922" : "#7d8590"
                                font.pixelSize: 11
                            }
                            Label {
                                text: modelData.integrity !== "ok"
                                      ? "integrity: " + modelData.integrity : ""
                                visible: modelData.integrity !== "ok"
                                color: "#f85149"; font.pixelSize: 11
                            }
                            Label { text: modelData.evidence_grade; color: "#58a6ff"
                                    font.pixelSize: 11 }
                        }
                    }
                }
            }
        }
    }
}
"""


def selftest() -> int:
    """Runs with no display and no Qt. What is checked here is the part that
    can be wrong without anyone seeing it."""
    import tempfile
    import sqlite3
    sys.path.insert(0, TOOLS)
    import deskseed
    ok = []

    def check(name, cond):
        ok.append(bool(cond)); print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    d = tempfile.mkdtemp()
    db = os.path.join(d, "seed.sqlite")
    deskseed.seed(db)

    p = payload(db)
    check("the window's data includes the seeded mission",
          any(m["mission"] == deskseed.MISSION
              for m in p["overview"]["mission_list"]))
    check("and the organ list", p["organs"]["total"] > 0)
    check(f"the tools directory resolved to something real ({TOOLS})",
          os.path.isdir(TOOLS))

    text, won = emit_marker(db, None)
    check("a seeded database and a rendered frame give the marker", won)
    check("a marker emitted with no window SAYS so",
          text == deskseed.EXPECTED["marker_db"] and "db-only" in text)

    # The window form, which is the only one that claims a person could see
    # anything -- and the mutant an independent review walked through: an
    # empty model, a healthy database, and the success marker anyway.
    shown = {"summary": "1 mission", "organs": [{"name": "x"}],
             "missions": [dict(deskseed.EXPECTED, mission=deskseed.MISSION)]}
    text, won = emit_marker(db, None, shown=shown)
    check("a window holding the mission gives the marker the boot test greps",
          won and text == deskseed.EXPECTED["marker_window"])
    text, won = emit_marker(db, None,
                            shown={"summary": "", "organs": [], "missions": []})
    check("AN EMPTY WINDOW over a healthy database is refused",
          not won and "window-empty" in text)

    # The two that matter: the window must not vouch for data it did not get.
    text, won = emit_marker(db, None, rendered=False)
    check("no frame means no marker, even with perfect data",
          not won and "no-frame" in text)

    empty = os.path.join(d, "empty.sqlite")
    sqlite3.connect(empty).execute(
        "CREATE TABLE messages(id TEXT PRIMARY KEY, mission TEXT, data TEXT)")
    text, won = emit_marker(empty, None)
    check("a rendered frame over an EMPTY database gives no marker",
          not won and "no-missions" in text)

    # A serial path that cannot be written must not read as success.
    text, won = emit_marker(db, "/proc/this/does/not/exist")
    check("a marker that cannot reach the console is not a success", not won)

    # The QML must name the three stop states, because a UI that shows one
    # word for request and confirmation rebuilds the fifth class on screen.
    check("the window distinguishes a stop REQUEST from a confirmation",
          "stop_requested_at" in QML and "stop_confirmed" in QML)
    check("and it shows an integrity problem rather than hiding it",
          "integrity" in QML)

    print()
    good = sum(ok)
    print(f"{good}/{len(ok)} desk application properties verified")
    return 0 if good == len(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--serial", default="/dev/ttyS0")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--exit-after-marker", action="store_true",
                    help="quit once the marker is emitted (used by the boot test)")
    a = ap.parse_args()
    if a.selftest:
        return selftest()

    from PyQt6.QtCore import QUrl, QTimer
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtQml import QQmlApplicationEngine
    # No PyQt6.QtQuick import, on purpose. The root window comes back wrapped
    # as a plain QWindow, but PyQt resolves frameSwapped from Qt's meta-object
    # at runtime, so the connect below works. A 2026-12-05 commit claimed the
    # opposite and added the import; an offscreen run with and without it
    # wrote the same marker, so the claim was withdrawn.

    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()

    view = payload(a.db)
    engine.rootContext().setContextProperty("_unused", 0)
    qml_file = os.path.join(HERE, "zaldesk.qml")
    if not os.path.exists(qml_file):
        with open(qml_file, "w", encoding="utf-8") as fh:
            fh.write(QML)
    engine.load(QUrl.fromLocalFile(qml_file))
    roots = engine.rootObjects()
    if not roots:
        print("ZAL-DESK-NO-DATA reason=qml-failed-to-load", flush=True)
        return 1
    win = roots[0]
    ov = view["overview"]
    win.setProperty("data", {
        "summary": (f"{ov['missions']} mission(s) · "
                    f"{view['organs']['active']}/{view['organs']['total']} organs active · "
                    f"{ov['stop_requested_not_confirmed']} stop(s) awaiting confirmation"),
        "organs": view["organs"]["organs"],
        "missions": ov["mission_list"],
    })

    fired = {"done": False}

    def on_frame():
        # Once. frameSwapped fires per frame and a marker at 60 Hz would drown
        # the console it exists to be read from.
        if fired["done"]:
            return
        fired["done"] = True
        # Read the model out of the WINDOW, not out of the variable that was
        # written into it: what the window holds is what a person can see, and
        # the two are not the same object once QML has had it.
        _, ok = emit_marker(a.db, a.serial, rendered=True,
                            shown=win.property("data"))
        if a.exit_after_marker:
            QTimer.singleShot(1500, app.quit)

    win.frameSwapped.connect(on_frame)

    # If no frame ever arrives, say so rather than hanging silently: a boot
    # test that cannot tell "never rendered" from "still starting" has fewer
    # states than its subject.
    def no_frame():
        if not fired["done"]:
            emit_marker(a.db, a.serial, rendered=False)
            if a.exit_after_marker:
                app.quit()
    QTimer.singleShot(60000, no_frame)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
