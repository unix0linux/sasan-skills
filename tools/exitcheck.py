#!/usr/bin/env python3
"""The tools that judge the environment must exit non-zero when they fail.

run_all_tests.sh decides pass or fail by EXIT CODE. So a tool that prints FAIL
and exits 0 is recorded as a passing suite, and no amount of test coverage
elsewhere can see it: the runner is reading the one channel the tool is lying
on. That is the fifth defect class, and on 2026-11-29 three tools had it —
awaken_check.py, organ_audit.py and inventory.py all printed failures and
exited 0.

They were fixed. What was NOT added was a test that the failure path still
works, which is why `tools/mutate.py` could neuter sys.exit in awaken_check
and the whole 37-suite run stayed green. A guard whose success looks like
nothing happening is the first defect class; this file is the check that the
fifth-class fix has not quietly come undone.

Each check corrupts a copy, runs the tool, and requires a non-zero exit. The
control is the same tool on an unmodified copy, which must exit 0 — without
it, a tool that failed for an unrelated reason would look like a pass here.

  python3 -I tools/exitcheck.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# tool, an edit that must make it fail, what it is
CASES = [
    # NOTE on the anchor. This check used to corrupt the Schwarzschild line —
    # the same line tools/mutate.py's fifth-class mutation edits. Two files
    # reaching for one anchor meant the mutation pre-applied this check's own
    # edit, so the fixture looked "already gone", these assertions never ran,
    # and mutate.py scored `caught` from an exit code that came from stale
    # bookkeeping rather than from any detection. An agent proved it by
    # deleting the two assertions below outright and watching 12/12 stay green.
    # Different line on purpose, and a comment on both sides so the next person
    # does not re-collide them.
    ("tools/awaken_check.py",
     ('chk("Hydrogen ground state", E, -13.6057, 1e-4, " eV")',
      'chk("Hydrogen ground state", E, -99.9999, 1e-4, " eV")'),
     "a physical constant that no longer matches"),
]


def _run(argv, cwd):
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                          timeout=600)


def main() -> int:
    work = tempfile.mkdtemp(prefix="exitcheck-")
    tree = os.path.join(work, "t")
    shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc", "node_modules"))
    ok = []
    unjudged = []

    def check(name, cond):
        ok.append(bool(cond))
        print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    for rel, (old, new), why in CASES:
        full = os.path.join(tree, rel)
        src = open(full, encoding="utf-8").read()

        r = _run([sys.executable, "-I", rel], tree)
        if r.returncode == 77:
            # The tool judged nothing here (a package it needs is missing), so
            # its failure path cannot be judged either. Counting its 77 under
            # "exits NON-ZERO when broken" would be the right verdict from the
            # wrong cause; counting it as a failure is what kept CI's
            # no-packages job red on every run. Named, and not counted.
            unjudged.append(f"{rel}: " + (r.stdout or r.stderr).strip()[:120])
            continue
        check(f"{rel} exits 0 when everything is right", r.returncode == 0)

        if old not in src:
            check(f"{rel}: the text this check corrupts still exists", False)
            continue
        open(full, "w", encoding="utf-8").write(src.replace(old, new, 1))
        try:
            r = _run([sys.executable, "-I", rel], tree)
            check(f"{rel} exits NON-ZERO on {why} (got {r.returncode})",
                  r.returncode != 0)
            check(f"{rel} also says FAIL in its output, not only in its code",
                  "FAIL" in (r.stdout + r.stderr))
        finally:
            open(full, "w", encoding="utf-8").write(src)

    # The two tools fixed alongside awaken_check: an empty tree is a failure
    # they must report, and both used to report it with exit 0.
    aw = os.path.join(tree, "tools", "awaken_check.py")
    aw_src = open(aw, encoding="utf-8").read()
    real = "import astropy.units as u, astropy.constants as c,"
    if real in aw_src:
        open(aw, "w", encoding="utf-8").write(aw_src.replace(
            real, "import zal_no_such_package_anywhere.units as u, astropy.constants as c,", 1))
        try:
            r = _run([sys.executable, "-I", "tools/awaken_check.py"], tree)
        finally:
            open(aw, "w", encoding="utf-8").write(aw_src)
        check("tools/awaken_check.py with a package missing judges nothing and says so: "
              f"77 and SKIP, not a crash and not a pass (got {r.returncode})",
              r.returncode == 77 and "SKIP" in r.stdout)
    else:
        check("tools/awaken_check.py: the import this check replaces still exists", False)

    empty = os.path.join(work, "empty")
    os.makedirs(os.path.join(empty, "skills"), exist_ok=True)
    for rel in ("tools/organ_audit.py", "tools/inventory.py"):
        r = _run([sys.executable, "-I", os.path.join(tree, rel), empty], tree)
        check(f"{rel} exits NON-ZERO on an empty tree (got {r.returncode})",
              r.returncode != 0)

    print()
    for u in unjudged:
        print(f"  SKIP  {u}")
    good = sum(ok)
    print(f"{good}/{len(ok)} failure-exit properties verified"
          + (f", {len(unjudged)} tool(s) not judged here" if unjudged else ""))
    if good != len(ok):
        print("A tool that prints FAIL and exits 0 is recorded as a passing "
              "suite. The runner reads the exit code and nothing else.")
    return 0 if good == len(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
