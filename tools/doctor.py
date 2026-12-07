#!/usr/bin/env python3
"""What this machine needs to run this repository, and the exact commands to get it.

Written because the install instructions lived in three places -- README,
HANDOFF and the CI workflow -- and a 2026-12-07 audit found they disagreed:
README left out Pillow and PyQt6, HANDOFF left out Pillow, neither named
scipy's role, the stated Python floor was 3.10 where the code needs 3.9, and
a Mac's /usr/bin/python3 is 3.7, on which the suite used to report nine or
ten failures that were all one fact. This file is the one place, and it is
checked against the code it describes by its own selftest.

It must run on an OLD Python -- its first job is to tell you that yours is
too old -- so it uses nothing newer than 3.6 and only the standard library.

    python3 tools/doctor.py            what is here, what is missing, what to run
    python3 tools/doctor.py --json
    python3 tools/doctor.py --selftest

Exit 0: the whole test suite can run here. Exit 1: something it needs is
missing, and the commands to fix it were printed. Optional extras (the ISO
build, the desk window, the council) never change the exit code.
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys

FLOOR = (3, 9)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# import name, pip name, what needs it, needed for the full suite?
PACKAGES = [
    ("astropy", "astropy", "awaken_check (environment proof)", True),
    ("numpy", "numpy", "awaken_check", True),
    ("sympy", "sympy", "awaken_check", True),
    ("scipy", "scipy", "awaken_check", True),
    ("cryptography", "cryptography", "JAVIDAN signed backup and its tests", True),
    ("yaml", "PyYAML", "skillcheck (skill frontmatter)", True),
    ("PIL", "Pillow", "brandcheck pixel checks on the logo crops", True),
    ("PyQt6", "PyQt6", "the ZAL Desk window itself (not the suite)", False),
]

# program, what needs it, needed for the full suite?, apt package, brew formula
PROGRAMS = [
    ("openssl", "dezhscan selftest (real keys)", False, "openssl", "openssl@3"),
    ("ssh-keygen", "dezhscan selftest (OpenSSH formats)", False, "openssh-client", None),
    ("gh", "the council and CI, gapscan, watch", False, "gh", "gh"),
    ("qemu-system-x86_64", "booting the ISO (verify.py)", False, "qemu-system-x86", "qemu"),
    ("xorriso", "building the ISO", False, "xorriso", "xorriso"),
    ("grub-mkrescue", "building the ISO", False, "grub-common grub-pc-bin grub-efi-amd64-bin mtools", None),
    ("mksquashfs", "building the ISO", False, "squashfs-tools", "squashfs"),
    ("debootstrap", "building the ISO", False, "debootstrap", None),
]


def probe(which=shutil.which, find_spec=None, version=None, run=None, system=None,
          machine=None):
    """Everything here, as data. Each lookup can be replaced, for the selftest."""
    if find_spec is None:
        import importlib.util
        find_spec = importlib.util.find_spec
    version = version or tuple(sys.version_info[:3])
    run = run or _run
    system = system or platform.system()
    machine = machine or platform.machine()
    pkgs = []
    for mod, pip, why, req in PACKAGES:
        try:
            have = find_spec(mod) is not None
        except (ImportError, ValueError):
            have = False
        pkgs.append({"import": mod, "pip": pip, "for": why, "required": req, "present": have})
    progs = []
    for prog, why, req, apt, brew in PROGRAMS:
        path = which(prog)
        entry = {"program": prog, "for": why, "required": req, "present": bool(path),
                 "apt": apt, "brew": brew}
        if prog == "openssl" and path:
            out = run([path, "version"])
            entry["version"] = out.strip()
            # LibreSSL runs the selftest but cannot make PKCS#1 (-traditional),
            # Ed25519, X25519 or X448 keys, so those cases are not exercised.
            entry["full_coverage"] = out.startswith("OpenSSL 3")
        if prog == "gh" and path:
            entry["logged_in"] = run([path, "auth", "status"], code=True) == 0
        progs.append(entry)
    newer = [] if version >= FLOOR else _newer_pythons(which, run)
    return {"python": {"version": ".".join(map(str, version)), "executable": sys.executable,
                       "ok": version >= FLOOR, "newer_found": newer},
            "packages": pkgs, "programs": progs,
            "platform": {"system": system, "machine": machine,
                         "apt": bool(which("apt-get")), "brew": bool(which("brew"))}}


def _run(argv, code=False):
    # stderr kept apart: a child Python started from an old one can print
    # "Could not find platform dependent libraries" first, and merged into
    # stdout that line hid the version and the 3.12 already installed here.
    try:
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return 1 if code else ""
    return r.returncode if code else r.stdout


def _newer_pythons(which, run):
    found = []
    names = ["python3.%d" % n for n in range(14, FLOOR[1] - 1, -1)]
    extra = [os.path.expanduser("~/.local/python3.12/bin/python3.12"),
             "/opt/homebrew/bin/python3", "/usr/local/bin/python3"]
    for cand in [which(n) for n in names] + [p for p in extra if os.path.exists(p)]:
        if not cand or cand in found:
            continue
        out = run([cand, "-I", "-c", "import sys; print('%d.%d' % sys.version_info[:2])"]).strip()
        out = out.splitlines()[-1] if out else ""
        m = re.match(r"^(\d+)\.(\d+)$", out)
        if m and (int(m.group(1)), int(m.group(2))) >= FLOOR:
            found.append(cand)
    return found


def advice(state):
    """The commands for what is missing -- only what is missing, for this OS."""
    lines, plat = [], state["platform"]
    py = state["python"]
    mac = plat["system"] == "Darwin"
    if not py["ok"]:
        lines.append("# Python %s is below %d.%d." % (py["version"], FLOOR[0], FLOOR[1]))
        if py["newer_found"]:
            lines.append("# A newer one is already here: %s" % py["newer_found"][0])
            lines.append("%s -m venv .venv" % py["newer_found"][0])
        elif mac and plat["machine"] == "x86_64":
            # Homebrew stopped building for Intel Macs in September 2026, and
            # on this project's Intel Mac `brew install` failed outright.
            lines.append("# Intel Mac: Homebrew no longer builds here. Use the python.org")
            lines.append("# installer (universal2), then:  python3.12 -m venv .venv")
        elif mac:
            lines.append("brew install python@3.12  &&  python3.12 -m venv .venv")
        else:
            lines.append("sudo apt-get install -y python3 python3-venv  &&  python3 -m venv .venv")
    missing_pip = [p["pip"] for p in state["packages"] if not p["present"]]
    if missing_pip or not py["ok"]:
        if py["ok"] and not os.environ.get("VIRTUAL_ENV"):
            lines.append("%s -m venv .venv" % (sys.executable or "python3"))
        lines.append(". .venv/bin/activate")
        lines.append("python -m pip install -r requirements.txt"
                     + ("   # PyQt6 too, for the desk window: -r requirements-desk.txt"
                        if any(p["pip"] == "PyQt6" for p in state["packages"] if not p["present"]) else ""))
    progs = [p for p in state["programs"] if not p["present"]
             or (p["program"] == "openssl" and not p.get("full_coverage", True))]
    if progs:
        if mac and plat["machine"] == "x86_64":
            lines.append("# Intel Mac: Homebrew no longer builds these. What they serve is")
            lines.append("# optional here -- the ISO is built and booted on Linux, and LibreSSL")
            lines.append("# runs the dezhscan selftest with fewer key types:")
            lines.append("#   " + ", ".join(p["program"] for p in progs))
        elif mac and plat["brew"]:
            formulas = sorted({p["brew"] for p in progs if p["brew"]})
            if formulas:
                lines.append("brew install " + " ".join(formulas))
            if any(p["program"] == "openssl" for p in progs):
                lines.append('export PATH="$(brew --prefix openssl@3)/bin:$PATH"   # keg-only')
            linux_only = [p["program"] for p in progs if not p["brew"]]
            if linux_only:
                lines.append("# Linux only, no Homebrew equivalent: " + ", ".join(linux_only)
                             + " -- the ISO is built on Linux, not on a Mac")
        elif plat["apt"]:
            pk = sorted({w for p in progs if p["apt"] for w in p["apt"].split()})
            lines.append("sudo apt-get install -y " + " ".join(pk))
    gh = next(p for p in state["programs"] if p["program"] == "gh")
    if gh["present"] and not gh.get("logged_in"):
        lines.append("gh auth login --hostname github.com --git-protocol https --web")
    return lines


def suite_ready(state):
    return state["python"]["ok"] and all(p["present"] for p in state["packages"] if p["required"])


def report(state):
    ok = lambda b: "ok     " if b else "MISSING"
    py = state["python"]
    print("Python   %s  %s  (needs %d.%d or newer)  %s" % (
        ok(py["ok"]), py["version"], FLOOR[0], FLOOR[1], py["executable"]))
    print("\nPython packages")
    for p in state["packages"]:
        print("  %s  %-13s %s%s" % (ok(p["present"]), p["pip"], p["for"],
                                     "" if p["required"] else "   [optional]"))
    print("\nPrograms (none needed for the suite itself)")
    for p in state["programs"]:
        note = ""
        if p["program"] == "openssl" and p["present"]:
            note = "  %s%s" % (p.get("version", ""), "" if p.get("full_coverage")
                               else "  -- LibreSSL: some key types are not exercised")
        if p["program"] == "gh" and p["present"]:
            note = "  logged in" if p.get("logged_in") else "  NOT logged in"
        print("  %s  %-20s %s%s" % (ok(p["present"]), p["program"], p["for"], note))
    cmds = advice(state)
    print("\n" + ("The whole test suite can run here." if suite_ready(state)
                  else "The test suite cannot fully run here yet."))
    if cmds:
        print("\nTo fix what is missing, from the repository root:\n")
        for c in cmds:
            print("    " + c)
    print("\nThen:  PYTHON=.venv/bin/python ./tools/run_all_tests.sh" if not suite_ready(state)
          else "\nRun it:  ./tools/run_all_tests.sh   (or PYTHON=<this python> ./tools/run_all_tests.sh)")


def selftest():
    ok = []

    def check(name, cond):
        ok.append(bool(cond))
        print("  %s  %s" % ("PASS" if cond else "FAIL", name))

    none = lambda name: None
    every = lambda name: "/usr/bin/" + name
    no_mod = lambda mod: None
    all_mod = lambda mod: object()
    fake_run = lambda argv, code=False: (0 if code else ("LibreSSL 3.3.6" if argv[-1] == "version" else ""))

    s = probe(which=none, find_spec=no_mod, version=(3, 7, 3), run=fake_run, system="Darwin")
    check("Python 3.7 is below the floor and not ready", not s["python"]["ok"] and not suite_ready(s))
    cmds = advice(s)
    check("and the advice says so before anything else", cmds and "below 3.9" in cmds[0])
    check("a missing package is installed from requirements.txt", any("requirements.txt" in c for c in cmds))

    s = probe(which=none, find_spec=no_mod, version=(3, 7, 3), run=fake_run, system="Darwin",
              machine="x86_64")
    s["platform"]["brew"] = True
    check("an Intel Mac is never told to brew install (Homebrew no longer builds there)",
          not any(c.startswith("brew ") for c in advice(s)))

    s = probe(which=every, find_spec=all_mod, version=(3, 12, 1), run=fake_run, system="Darwin",
              machine="arm64")
    s["platform"]["brew"] = True
    check("3.12 with every package is ready", suite_ready(s))
    check("LibreSSL is seen as partial coverage",
          not next(p for p in s["programs"] if p["program"] == "openssl")["full_coverage"])
    check("and the advice on a Mac is brew's openssl@3, put on PATH",
          any("openssl@3" in c for c in advice(s)) and any("brew --prefix openssl@3" in c for c in advice(s)))

    s = probe(which=lambda n: None if n in ("qemu-system-x86_64", "xorriso") else "/usr/bin/" + n,
              find_spec=all_mod, version=(3, 11, 0), run=lambda a, code=False: 0 if code else "OpenSSL 3.0.13",
              system="Linux")
    s["platform"]["apt"] = True
    adv = " ".join(advice(s))
    check("on Debian the advice is apt, and names only what is missing",
          "apt-get install" in adv and "qemu-system-x86" in adv and "xorriso" in adv and "debootstrap" not in adv)
    check("a program missing never makes the suite not ready", suite_ready(s))

    s = probe(which=none, find_spec=lambda m: None if m == "PyQt6" else object(), version=(3, 12, 0),
              run=fake_run, system="Linux")
    check("PyQt6 missing is optional: the suite is still ready", suite_ready(s))

    # And the tables must describe the code. Every third-party module a tool
    # imports at top level, or inside a guard, has to be in PACKAGES.
    import ast
    stdlib = set(getattr(sys, "stdlib_module_names", ())) or None
    imported = set()
    for d, _, fs in os.walk(os.path.join(ROOT, "tools")):
        for f in fs:
            if not f.endswith(".py"):
                continue
            try:
                tree = ast.parse(open(os.path.join(d, f), encoding="utf-8").read())
            except (SyntaxError, UnicodeDecodeError):
                continue
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    imported.update(a.name.split(".")[0] for a in n.names)
                elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                    imported.add(n.module.split(".")[0])
    known = {m for m, _, _, _ in PACKAGES}
    if stdlib is not None:
        local = {os.path.splitext(f)[0] for d, _, fs in os.walk(os.path.join(ROOT, "tools")) for f in fs}
        local |= {"zaldesk", "deskseed"}
        third = sorted(m for m in imported if m not in stdlib and m not in local and m != "__future__")
        check("every third-party import under tools/ is in this file's table (unknown: %s)"
              % (", ".join(m for m in third if m not in known) or "none"),
              all(m in known for m in third))
    req = open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8").read()
    listed = {l.split("#")[0].strip().split(">")[0].split("=")[0].strip().lower()
              for l in req.splitlines() if l.split("#")[0].strip()}
    want = {p.lower() for _, p, _, r in PACKAGES if r}
    check("requirements.txt lists exactly the packages the suite needs (diff: %s)"
          % (sorted(want ^ listed) or "none"), listed == want)

    print("\n%d/%d doctor properties verified" % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main():
    if "--selftest" in sys.argv:
        return selftest()
    state = probe()
    if "--json" in sys.argv:
        print(json.dumps(dict(state, advice=advice(state), suite_ready=suite_ready(state)), indent=1))
    else:
        report(state)
    return 0 if suite_ready(state) else 1


if __name__ == "__main__":
    sys.exit(main())
