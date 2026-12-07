#!/usr/bin/env python3
"""Test the test runner.

`tools/run_all_tests.sh` is the instrument every other claim in this
repository is read through. "43 passed, 0 failed" is the sentence that
appears in the README, in the plugin manifests, in the council and in every
report. Until this file existed, nothing tested it.

It had a hole, and the hole was the fifth defect class -- a result channel
with fewer states than the result -- sitting in the one place where that
costs the most:

    case "$out" in *"SKIP"*) printf 'SKIP\\n'; return 0;; esac

A suite that genuinely FAILED, while printing the word SKIP anywhere in its
output, was reported SKIP and counted as neither a pass nor a failure.
Proved before the fix:

    a suite that genuinely failed      SKIP
    pass=0 fail=0

That is not hypothetical. tools/liveiso/deskwiring.py prints a per-check
`SKIP` line on any machine without root -- which is every developer laptop,
including the Mac this project is moving to. A real failure there would have
disappeared into a count nobody reads twice.

SKIP is now an exit code: 77, the automake convention, which
tools/liveiso/verify.py already used. The three states a suite can be in are
now carried by three distinct exit codes and nothing else.

Each property below is checked by running the real `run()` function from the
real script against a synthetic suite built to produce exactly one state.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "run_all_tests.sh")


def _harness(body_lines):
    """Run the real run() from run_all_tests.sh over synthetic suites.

    The function is taken out of the real file rather than copied here: a
    copy would pass forever while the script it claims to test drifted away
    from it, which is the defect this whole file is about one level up.
    """
    with open(RUNNER, encoding="utf-8") as fh:
        src = fh.read()
    start = src.index("fail=0")
    end = src.index('echo "ZAL-TEST-SUITE"')
    preamble = src[start:end]
    script = preamble + "\n" + "\n".join(body_lines) + \
        '\necho "RESULT pass=$pass fail=$fail skip=$skip"\n'
    r = subprocess.run(["bash", "-c", script], capture_output=True,
                       text=True, timeout=120, cwd=os.path.dirname(HERE))
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")),
                "RESULT (missing)")
    return r.stdout, dict(
        (k, int(v)) for k, v in
        (p.split("=") for p in line.split()[1:]) ) if "missing" not in line else {}


def _suite(d, name, code, lines):
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8") as fh:
        for l in lines:
            fh.write(f"print({l!r})\n")
        fh.write(f"raise SystemExit({code})\n")
    return p


def selftest() -> int:
    ok = []

    def check(name, cond):
        ok.append(bool(cond))
        print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    d = tempfile.mkdtemp()
    py = sys.executable

    good = _suite(d, "good.py", 0, ["  PASS  everything worked"])
    bad = _suite(d, "bad.py", 1, ["  FAIL  it did not"])
    skipped = _suite(d, "skip.py", 77, ["SKIP: a precondition is not met"])
    # The exact shape that defeated the old runner.
    liar = _suite(d, "liar.py", 1,
                  ["  SKIP  one precondition was unmet",
                   "  FAIL  and something REALLY failed"])

    out, r = _harness([f'run "good" {py} -I {good}'])
    check("a suite that exits 0 is a PASS", r.get("pass") == 1 and
          r.get("fail") == 0 and "PASS" in out)

    out, r = _harness([f'run "bad" {py} -I {bad}'])
    check("a suite that exits 1 is a FAIL", r.get("fail") == 1)
    check("and the failure output is shown, not swallowed", "it did not" in out)

    out, r = _harness([f'run "skip" {py} -I {skipped}'])
    check("a suite that exits 77 is a SKIP", r.get("skip") == 1)
    check("and a SKIP is neither a pass nor a failure",
          r.get("pass") == 0 and r.get("fail") == 0)

    # THE ONE THIS FILE EXISTS FOR.
    out, r = _harness([f'run "liar" {py} -I {liar}'])
    check("a FAILING suite that prints the word SKIP is still a FAIL",
          r.get("fail") == 1)
    check("and its real failure line is printed",
          "REALLY failed" in out)

    # And the reverse: a passing suite with a per-check SKIP line is a pass,
    # because one unmet precondition among many is not a skipped suite. This
    # is deskwiring.py on any machine without root.
    partial = _suite(d, "partial.py", 0,
                     ["  PASS  twelve things were checked",
                      "  SKIP  the thirteenth needs root"])
    out, r = _harness([f'run "partial" {py} -I {partial}'])
    check("a PASSING suite with a per-check SKIP line is still a PASS",
          r.get("pass") == 1 and r.get("skip") == 0)

    out, r = _harness([f'run "a" {py} -I {good}', f'run "b" {py} -I {bad}',
                       f'run "c" {py} -I {skipped}'])
    check("the three states are counted separately in one run",
          (r.get("pass"), r.get("fail"), r.get("skip")) == (1, 1, 1))

    # A suite that cannot be started at all is a failure, not a skip: a
    # missing file and an unmet precondition are different facts.
    out, r = _harness([f'run "absent" {py} -I {d}/nope.py'])
    check("a suite that cannot even start is a FAIL", r.get("fail") == 1)

    # The real script must still declare all three counts, so a run that
    # tested nothing cannot print the same line as a run that tested
    # everything.
    with open(RUNNER, encoding="utf-8") as fh:
        src = fh.read()
    check("the runner reports the skipped count, always",
          "skipped" in src.split('echo "$pass')[1].split("\n")[0])
    # Comments stripped first. The runner's own comment QUOTES the old
    # substring match to explain what was wrong with it, and the first
    # version of this check read that comment as code and failed. A check
    # that cannot tell a line of code from a line about code is the same
    # mistake one level down.
    code = "\n".join(l for l in src.splitlines()
                     if not l.lstrip().startswith("#"))
    check("and no longer decides anything by matching text in the output",
          '*"SKIP"*' not in code)

    # The interpreter floor, on the WHOLE real script: a stand-in "python"
    # that is too old. It must stop before any suite runs, say what it found
    # and what to do, and answer 77 -- it judged nothing. Without this the
    # suite ran on a Mac's /usr/bin/python3 (3.7) and reported nine or ten
    # failures that were all the same single fact.
    old = os.path.join(d, "python-too-old")
    with open(old, "w", encoding="utf-8") as fh:
        fh.write('#!/bin/sh\ncase "$*" in *version_info*) exit 1;; esac\necho 3.7.0\n')
    os.chmod(old, 0o755)
    r = subprocess.run(["sh", RUNNER], capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHON=old))
    check("an interpreter below the floor stops the suite with 77 and says so "
          f"(exit {r.returncode})",
          r.returncode == 77 and "3.9 or newer is required" in r.stdout
          and "3.7.0" in r.stdout and " passed, " not in r.stdout)

    print(f"\n{sum(ok)}/{len(ok)} runner properties verified")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__.splitlines()[0])
    print("run with --selftest")
