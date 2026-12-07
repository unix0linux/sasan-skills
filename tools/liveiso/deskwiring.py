#!/usr/bin/env python3
"""Check the desktop image's wiring WITHOUT booting it.

A boot of the desk ISO costs five to ten minutes and needs qemu and root. That
expense is the reason this part of the project drifted: the audit found that
the three skills holding nine of eleven findings were exactly the three whose
claims rest on something a test cannot cheaply re-run. The graphical boot is
the worst case of it -- `verify.py --mode desk` has never once succeeded, and
every diagnosis of why has been made by reading the build script and guessing.

Two of those guesses were wrong. The first blamed a kernel version mismatch;
the real cause was one missing transitive module. The next two fixes were
applied without a test and both failed silently.

So the wiring gets a cheap oracle. Every check here reads a root filesystem --
a chroot, a mounted squashfs, or a synthetic fixture -- and answers in under a
second. None of them prove the desktop renders; a boot is still the only thing
that can. What they do is make the failures that have actually happened
impossible to ship again, and each one is proved to be able to FAIL by
building the broken root it is meant to catch:

  --root /tmp/dchroot          check a built image
  --selftest                   prove each check catches its own break

The bugs these were written from, all three found in one review:

  1. `id -u zal` ran on the BUILD HOST and then skipped creating the user in
     the IMAGE. On a host with a zal user, SDDM shipped set to autologin a
     user who does not exist, graphical.target never completed, and the relay
     timed out after 120 seconds -- the observed symptom exactly.
  2. the session user was told to write /run/zal-desk-marker, and /run is
     root-owned and mode 755, so the write failed and the marker never
     reached the console. A failed marker write and a desktop that never drew
     look identical in the serial log.
  3. the relay was ordered `After=graphical.target` while being `WantedBy` it,
     so the one unit whose job is to report that the graphical session failed
     could be blocked by the graphical session failing.
"""
import argparse
import os
import re
import sys

OK, BAD = "ok", "broken"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Where Debian trixie installs these, and which package installs each. Read
# from packages.debian.org/trixie/amd64/<package>/filelist, not guessed. A
# module the app imports that is missing from these tables is reported, not
# passed: an unknown import is exactly the case this exists to stop.
PYQT_DIR = "/usr/lib/python3/dist-packages/PyQt6"
QML_DIR = "/usr/lib/x86_64-linux-gnu/qt6/qml"
PYQT_PACKAGE = {"QtCore": "python3-pyqt6", "QtGui": "python3-pyqt6",
                "QtQml": "python3-pyqt6.qtqml", "QtQuick": "python3-pyqt6.qtquick"}
QML_PACKAGE = {"QtQuick": "qml6-module-qtquick",
               "QtQuick.Controls": "qml6-module-qtquick-controls",
               "QtQuick.Layouts": "qml6-module-qtquick-layouts"}


def _pyqt_imports(src):
    """PyQt6 modules a Python source imports, read from import lines only."""
    mods = set(re.findall(r"(?m)^\s*(?:from|import)\s+PyQt6\.(\w+)", src))
    for names in re.findall(r"(?m)^\s*from\s+PyQt6\s+import\s+([\w ,]+)", src):
        mods.update(n.strip() for n in names.split(",") if n.strip())
    return sorted(mods)


def _qml_imports(src):
    return sorted(set(re.findall(r"(?m)^\s*import\s+([A-Za-z][\w.]*)", src)))


def build_script_problems(repo=REPO):
    """Does the desk package list install what the desk app imports?

    The image check below only runs against a BUILT root, and building one
    needs Linux and root. This runs on any machine in milliseconds, against
    the repository: the app's own imports, mapped to Debian packages, each of
    which must appear in the desk profile's package list.
    """
    script = _read(repo, "tools/liveiso/build_debian_live.sh")
    m = re.search(r'\[ "\$PROFILE" = desk \] && EXTRA="(.*?)"', script, re.S)
    if not m:
        return ["the desk package list was not found in build_debian_live.sh"]
    listed = {p.strip() for p in m.group(1).replace("\\\n", "").split(",")
              if p.strip()}
    py = _pyqt_imports(_read(repo, "desk/zaldesk.py"))
    qml = _qml_imports(_read(repo, "desk/zaldesk.qml"))
    if not py:
        return ["no PyQt6 import found in desk/zaldesk.py; nothing was checked"]
    out = []
    for mod in py:
        pkg = PYQT_PACKAGE.get(mod)
        if pkg is None:
            out.append(f"PyQt6.{mod} has no known Debian package; add it to PYQT_PACKAGE")
        elif pkg not in listed:
            out.append(f"PyQt6.{mod} needs {pkg}, which the desk profile does not install")
    for mod in qml:
        pkg = QML_PACKAGE.get(mod)
        if pkg is None:
            out.append(f"QML {mod} has no known Debian package; add it to QML_PACKAGE")
        elif pkg not in listed:
            out.append(f"QML {mod} needs {pkg}, which the desk profile does not install")
    return out


def _read(root, path, default=""):
    try:
        with open(os.path.join(root, path.lstrip("/")), encoding="utf-8",
                  errors="replace") as fh:
            return fh.read()
    except OSError:
        return default


def _resolve_in_root(root, path, hops=40):
    """Resolve `path` the way the BOOTED image would, never touching the host.

    os.path.realpath follows an absolute symlink such as
    default.target -> /lib/systemd/system/graphical.target into the BUILD
    HOST's /lib. On a Linux host that file happens to exist, so the check
    passed; on a Mac it does not, so a correctly wired image failed. Either
    way the verdict described the host, not the image -- the seventh class.
    Every component is resolved here, so a merged-/usr link (/lib -> usr/lib)
    inside the image is followed too. Returns the image path, or None if it
    dangles or loops.
    """
    parts = [p for p in path.split("/") if p]
    done = []
    while parts:
        if hops <= 0:
            return None
        part = parts.pop(0)
        if part == ".":
            continue
        if part == "..":
            if done:
                done.pop()
            continue
        full = os.path.join(root, *done, part)
        if os.path.islink(full):
            hops -= 1
            target = os.readlink(full)
            if target.startswith("/"):
                done = []
            parts = [p for p in target.split("/") if p] + parts
            continue
        if not os.path.lexists(full):
            return None
        done.append(part)
    return "/" + "/".join(done)


def _passwd_users(root):
    return {ln.split(":", 1)[0] for ln in _read(root, "/etc/passwd").splitlines()
            if ":" in ln}


def _autologin_user(root):
    d = os.path.join(root, "etc/sddm.conf.d")
    text = _read(root, "/etc/sddm.conf")
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            text += "\n" + _read(root, f"/etc/sddm.conf.d/{f}")
    m = re.search(r"(?mi)^\s*User\s*=\s*(\S+)", text)
    return m.group(1) if m else None


def _tmpfiles_dirs(root):
    """Directories tmpfiles.d creates, as {path: owner}."""
    out = {}
    for base in ("etc/tmpfiles.d", "usr/lib/tmpfiles.d"):
        d = os.path.join(root, base)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            for ln in _read(root, f"/{base}/{f}").splitlines():
                p = ln.split()
                if len(p) >= 5 and p[0] in ("d", "D"):
                    out[p[1]] = p[3]
    return out


def checks(root):
    """Every check, as (name, verdict, detail). Verdict is OK or BAD."""
    res = []

    def say(name, good, detail=""):
        res.append((name, OK if good else BAD, detail))

    users = _passwd_users(root)
    say("the session user exists IN THE IMAGE", "zal" in users,
        f"/etc/passwd has {len(users)} user(s); zal "
        f"{'present' if 'zal' in users else 'ABSENT'}")

    au = _autologin_user(root)
    say("an autologin user is configured", au is not None, f"user={au!r}")
    # The bug that cost a boot: these two were allowed to disagree.
    say("and the autologin user is one that exists",
        au is not None and au in users,
        f"autologin={au!r}; exists={au in users if au else False}")

    unit = _read(root, "/etc/systemd/system/zal-desk-marker.service")
    say("the marker relay unit is installed", bool(unit.strip()),
        f"{len(unit)} byte(s)")
    say("the relay is not ordered after the target that pulls it in",
        bool(unit.strip()) and not re.search(
            r"(?m)^\s*After\s*=.*\bgraphical\.target\b", unit),
        "After= must not name graphical.target while WantedBy does")
    say("the relay is reachable even if the graphical session never comes up",
        os.path.islink(os.path.join(
            root, "etc/systemd/system/multi-user.target.wants/"
                  "zal-desk-marker.service")),
        "wanted by multi-user.target as well as graphical.target")

    launcher = _read(root, "/usr/local/bin/zal-desk")
    m = re.search(r"--serial\s+(\S+)", launcher)
    serial = m.group(1) if m else None
    say("the launcher names a marker path", serial is not None,
        f"serial={serial!r}")
    dirs = _tmpfiles_dirs(root)
    parent = os.path.dirname(serial) if serial else None
    say("the session user can write that path",
        parent in dirs and dirs[parent] == "zal",
        f"parent={parent!r}; tmpfiles owner={dirs.get(parent)!r}; "
        f"/run itself is root-owned 755, so a bare /run/... cannot work")

    real = _resolve_in_root(root, "/etc/systemd/system/default.target")
    tgt = os.path.basename(real) if real else None
    say("the image boots to a graphical target", tgt == "graphical.target",
        f"default.target -> {tgt!r}")

    app = os.path.join(root, "opt/zal/desk/zaldesk.py")
    say("the desktop application is in the image", os.path.exists(app),
        f"/opt/zal/desk/zaldesk.py {'present' if os.path.exists(app) else 'ABSENT'}")

    # The file being there is presence, the second class. It said nothing
    # about whether the app could start, and it could not: the image shipped
    # without PyQt6. So read what the app imports, from the copy IN THE IMAGE,
    # and require every one of those modules to be installed there.
    py = _pyqt_imports(_read(root, "/opt/zal/desk/zaldesk.py"))
    absent = [m for m in py if not any(
        f.startswith(m + ".") and f.endswith(".so")
        for f in (os.listdir(os.path.join(root, PYQT_DIR.lstrip("/")))
                  if os.path.isdir(os.path.join(root, PYQT_DIR.lstrip("/"))) else []))]
    say("the Qt bindings the application imports are installed IN THE IMAGE",
        bool(py) and not absent,
        f"imports {py or 'NOTHING READABLE'}; missing {absent or 'none'}")

    qml = _qml_imports(_read(root, "/opt/zal/desk/zaldesk.qml"))
    gone = [q for q in qml if not os.path.exists(os.path.join(
        root, QML_DIR.lstrip("/"), *q.split("."), "qmldir"))]
    say("and the QML modules its window loads are installed",
        bool(qml) and not gone,
        f"imports {qml or 'NOTHING READABLE'}; missing {gone or 'none'}")

    return res


# --------------------------------------------------------------------------
# The fixture. A check that has never failed is not known to be able to.
# --------------------------------------------------------------------------

def _fixture(d, break_=None):
    """A minimal root with the wiring right, or with one named thing wrong."""
    def w(path, text, link=None):
        full = os.path.join(d, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        if link:
            if os.path.lexists(full):
                os.remove(full)
            os.symlink(link, full)
        else:
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(text)

    w("/etc/passwd", "root:x:0:0:root:/root:/bin/bash\n"
      + ("" if break_ == "no-user" else "zal:x:1000:1000::/home/zal:/bin/bash\n"))
    au = "ghost" if break_ == "autologin-ghost" else "zal"
    w("/etc/sddm.conf.d/autologin.conf",
      "" if break_ == "no-autologin" else f"[Autologin]\nUser={au}\nSession=plasma\n")
    after = ("After=graphical.target" if break_ == "relay-after-target"
             else "After=multi-user.target")
    w("/etc/systemd/system/zal-desk-marker.service",
      "" if break_ == "no-relay" else
      f"[Unit]\nDescription=relay\n{after}\n[Service]\nExecStart=/bin/true\n"
      "[Install]\nWantedBy=graphical.target\n")
    if break_ != "relay-not-wanted":
        w("/etc/systemd/system/multi-user.target.wants/zal-desk-marker.service",
          "", link="../zal-desk-marker.service")
    serial = "/run/zal-desk-marker" if break_ == "unwritable-marker" \
        else "/run/zal-desk/marker"
    w("/usr/local/bin/zal-desk",
      f"#!/bin/sh\nexec python3 /opt/zal/desk/zaldesk.py --serial {serial}\n")
    if break_ != "no-tmpfiles":
        owner = "root" if break_ == "tmpfiles-root" else "zal"
        w("/etc/tmpfiles.d/zal-desk.conf", f"d /run/zal-desk 0775 {owner} {owner} -\n")
    # Merged /usr, as Debian 13 ships it: /lib is a relative link to usr/lib,
    # and the units live under /usr/lib. The graphical unit is left out for
    # "target-missing": a default.target that dangles IN THE IMAGE is broken
    # however healthy the build host's /lib is.
    w("/lib", "", link="usr/lib")
    w("/usr/lib/systemd/system/multi-user.target", "[Unit]\n")
    if break_ != "target-missing":
        w("/usr/lib/systemd/system/graphical.target", "[Unit]\n")
    w("/etc/systemd/system/default.target", "",
      link="/lib/systemd/system/"
           + ("multi-user.target" if break_ == "text-target" else "graphical.target"))
    if break_ != "no-app":
        w("/opt/zal/desk/zaldesk.py",
          "# the application\n" if break_ == "app-unreadable" else
          "def main():\n"
          "    from PyQt6.QtCore import QUrl\n"
          "    from PyQt6.QtQml import QQmlApplicationEngine\n"
          "    from PyQt6 import QtQuick  # noqa: F401\n")
        w("/opt/zal/desk/zaldesk.qml",
          "import QtQuick\nimport QtQuick.Controls\nApplicationWindow {}\n")
    # What Debian installs for those imports, minus one thing per break.
    for mod in ("QtCore", "QtGui", "QtQml", "QtQuick"):
        if not (break_ == "no-pyqt-qml" and mod == "QtQml"):
            w(f"{PYQT_DIR}/{mod}.abi3.so", "")
    for q in ("QtQuick", "QtQuick/Controls"):
        if not (break_ == "no-qml-controls" and q == "QtQuick/Controls"):
            w(f"{QML_DIR}/{q}/qmldir", "module x\n")
    return d


def selftest() -> int:
    import tempfile
    ok = []

    def check(name, cond):
        ok.append(bool(cond))
        print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    base = tempfile.mkdtemp()

    good = _fixture(os.path.join(base, "good"))
    res = checks(good)
    bad = [n for n, v, _ in res if v == BAD]
    check(f"a correctly wired root passes every check (failed: {bad or 'none'})",
          not bad)
    check(f"and there are enough checks to be worth running ({len(res)})",
          len(res) >= 9)

    # Each break, and the check that must catch it. The three at the top are
    # the three bugs an independent review found in the real build script.
    breaks = {
        "no-user": "the session user exists IN THE IMAGE",
        "unwritable-marker": "the session user can write that path",
        "relay-after-target":
            "the relay is not ordered after the target that pulls it in",
        "autologin-ghost": "and the autologin user is one that exists",
        "no-autologin": "an autologin user is configured",
        "no-relay": "the marker relay unit is installed",
        "relay-not-wanted":
            "the relay is reachable even if the graphical session never comes up",
        "no-tmpfiles": "the session user can write that path",
        "tmpfiles-root": "the session user can write that path",
        "text-target": "the image boots to a graphical target",
        "target-missing": "the image boots to a graphical target",
        "no-app": "the desktop application is in the image",
        # The one that was actually shipped: the app present, PyQt6 not.
        "no-pyqt-qml":
            "the Qt bindings the application imports are installed IN THE IMAGE",
        "no-qml-controls": "and the QML modules its window loads are installed",
        # And the vacuous pass: an app whose imports cannot be read must not
        # count as one whose imports are all satisfied.
        "app-unreadable":
            "the Qt bindings the application imports are installed IN THE IMAGE",
    }
    for name, want in breaks.items():
        r = _fixture(os.path.join(base, name), break_=name)
        got = {n: v for n, v, _ in checks(r)}
        check(f"breaking {name!r} is caught by: {want}", got.get(want) == BAD)

    # The build script, read from the repository itself rather than from a
    # fixture: this is the line the 2026-12-05 defect lived in, and a check
    # that only ever saw synthetic roots would not have caught it.
    probs = build_script_problems()
    check("the desk package list installs everything the desk app imports "
          f"({'; '.join(probs) or 'nothing missing'})", not probs)
    # And that check can fail: the same repository with one package dropped.
    mini = os.path.join(base, "repo-without-qtqml")
    for rel in ("tools/liveiso/build_debian_live.sh", "desk/zaldesk.py",
                "desk/zaldesk.qml"):
        text = _read(REPO, rel)
        if rel.endswith(".sh"):
            text = text.replace(",python3-pyqt6.qtqml", "")
        os.makedirs(os.path.dirname(os.path.join(mini, rel)), exist_ok=True)
        with open(os.path.join(mini, rel), "w", encoding="utf-8") as fh:
            fh.write(text)
    dropped = build_script_problems(mini)
    check("and a package list missing python3-pyqt6.qtqml is caught",
          any("python3-pyqt6.qtqml" in p for p in dropped))

    # And the write itself, as a real unprivileged user. A check that reads a
    # tmpfiles.d line is a check on a CONFIGURATION; this one is the write.
    import subprocess
    d = tempfile.mkdtemp()
    # mkdtemp is 0700, so an unprivileged user cannot TRAVERSE it, and the
    # write test would fail for a reason that has nothing to do with what it
    # measures -- a false negative is as useless as a false positive.
    os.chmod(d, 0o755)
    run = os.path.join(d, "run")
    os.makedirs(run)
    if os.geteuid() == 0:
        os.chmod(run, 0o755)
        bare = os.path.join(run, "marker")
        prog = ("import sys\n"
                "try:\n"
                f"    open({bare!r}, 'a').write('x')\n"
                "    print('WROTE')\n"
                "except OSError as e:\n"
                "    print('REFUSED', type(e).__name__)\n")
        out = subprocess.run([sys.executable, "-I", "-c", prog],
                             capture_output=True, text=True, timeout=60,
                             user=65534, group=65534).stdout
        check("an unprivileged user really CANNOT write into a 0755 root dir "
              f"({out.strip()})", "REFUSED" in out)
        owned = os.path.join(run, "zal-desk")
        os.makedirs(owned)
        os.chown(owned, 65534, 65534)
        prog2 = prog.replace(repr(bare), repr(os.path.join(owned, "marker")))
        out2 = subprocess.run([sys.executable, "-I", "-c", prog2],
                              capture_output=True, text=True, timeout=60,
                              user=65534, group=65534).stdout
        check(f"and CAN write into a directory it owns ({out2.strip()})",
              "WROTE" in out2)
    else:
        # Not a pass. An unrun check is reported as unrun.
        print("  SKIP  the real write test needs root to drop privileges")

    print(f"\n{sum(ok)}/{len(ok)} wiring properties verified")
    return 0 if all(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.root:
        ap.error("give --root <path to a built rootfs> or --selftest")
    if not os.path.isdir(a.root):
        print(f"no such root: {a.root}", file=sys.stderr)
        return 2
    res = checks(a.root)
    for name, verdict, detail in res:
        print(f"  {'PASS' if verdict == OK else 'FAIL'}  {name}")
        if verdict == BAD and detail:
            print(f"        {detail}")
    bad = [n for n, v, _ in res if v == BAD]
    print(f"\n{len(res) - len(bad)}/{len(res)} wiring checks passed")
    if bad:
        print("This image would not reach a graphical session, or would reach "
              "one whose marker cannot be read. Fix these before booting: a "
              "boot costs ten minutes and tells you less than this did.")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
