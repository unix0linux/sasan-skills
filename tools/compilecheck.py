#!/usr/bin/env python3
"""Every Python file in the repository must parse. Including the ones no suite runs.

This exists because `tools/liveiso/verify.py` shipped with a SyntaxError — a
duplicated `timeout=300,` argument, added by the very commit that was adding
timeout guards — and the suite reported `32 passed, 0 failed` on that tree. It
was invisible for one reason: liveiso is deliberately excluded from
run_all_tests.sh, because it needs QEMU and root. The exclusion was defended in
the README as a principle, and the principle is sound; what was missing was the
cheapest possible check on the excluded files.

A file that needs root to RUN still needs to parse. Parsing needs nothing.

Four tools are invoked by no suite at all: gapscan.py, libcheck.py,
liveiso/verify.py and zalos/zalcore.py. They are the ones this catches.
"""
import argparse
import pathlib
import sys

SKIP_PARTS = {".git", "__pycache__", ".pytest_cache", "node_modules"}


def python_files(root: pathlib.Path):
    for p in sorted(root.rglob("*.py")):
        if SKIP_PARTS & set(p.parts):
            continue
        yield p


def check(root: pathlib.Path) -> tuple[int, list[str]]:
    bad, n = [], 0
    for p in python_files(root):
        n += 1
        try:
            # compile(), not ast.parse(). A repeated keyword argument is legal
            # to PARSE and illegal to COMPILE, so ast.parse() let the exact
            # defect this tool exists for straight through — the selftest below
            # caught that on the first run. Lesson recorded rather than
            # quietly fixed: the obvious API was the wrong one.
            compile(p.read_text(encoding="utf-8"), str(p), "exec")
        except SyntaxError as e:
            bad.append(f"{p.relative_to(root)}:{e.lineno}: {e.msg}")
        except Exception as e:                       # unreadable, bad encoding
            bad.append(f"{p.relative_to(root)}: {type(e).__name__}: {e}")
    return n, bad


def selftest() -> int:
    """Prove the check can fail, on a file written for the purpose."""
    import tempfile, os
    ok = True
    with tempfile.TemporaryDirectory() as d:
        good = pathlib.Path(d) / "good.py"
        good.write_text("x = 1\n", encoding="utf-8")
        n, bad = check(pathlib.Path(d))
        ok &= (n == 1 and bad == [])
        print(f"  {'PASS' if n == 1 and not bad else 'FAIL'}  a valid file passes")

        # the exact defect that shipped
        broken = pathlib.Path(d) / "broken.py"
        broken.write_text(
            "import subprocess\n"
            "subprocess.run(['x'], timeout=300,\n"
            "               timeout=300,\n"
            "               capture_output=True)\n", encoding="utf-8")
        n, bad = check(pathlib.Path(d))
        caught = any("broken.py" in b and "timeout" in b for b in bad)
        ok &= caught
        print(f"  {'PASS' if caught else 'FAIL'}  a repeated keyword argument is caught"
              f" — the defect that shipped in liveiso/verify.py")

        nested = pathlib.Path(d) / "sub" / "deep.py"
        nested.parent.mkdir()
        nested.write_text("def f(:\n", encoding="utf-8")
        n, bad = check(pathlib.Path(d))
        deep = any("deep.py" in b for b in bad)
        ok &= deep
        print(f"  {'PASS' if deep else 'FAIL'}  a file in a subdirectory is reached")

        cached = pathlib.Path(d) / "__pycache__" / "junk.py"
        cached.parent.mkdir()
        cached.write_text("!!! not python\n", encoding="utf-8")
        n, bad = check(pathlib.Path(d))
        skipped = not any("junk.py" in b for b in bad)
        ok &= skipped
        print(f"  {'PASS' if skipped else 'FAIL'}  __pycache__ is not scanned")
    print()
    print("4/4 compile-check properties verified" if ok else "selftest FAILED")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()

    root = pathlib.Path(a.root).resolve()
    n, bad = check(root)
    for b in bad:
        print(f"  SyntaxError  {b}")
    print(f"{n} Python file(s) parsed, {len(bad)} that do not.")
    if bad:
        print("A file excluded from the suite because it needs QEMU or root "
              "still has to parse. Parsing needs nothing.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
