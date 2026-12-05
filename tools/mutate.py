#!/usr/bin/env python3
"""Break things on purpose and demand that the suite notices.

A suite that cannot fail proves nothing. This repository has shipped four
tests that passed on mutated code — three of them asserting that a NAME
appeared in the source rather than that the behaviour held — and on
2026-11-30 it reported "32 passed, 0 failed" on a tree containing a Python
file that would not parse. Green is not evidence. Green on a tree that was
deliberately broken is.

Each entry below is a real defect this project actually had, reduced to the
smallest edit that reproduces it. For each one the harness applies the edit,
runs ONLY the suite that is supposed to catch it, and requires a non-zero
exit. A mutation that survives is a hole in the suite, and the run fails.

The control matters as much: an unmutated tree must pass the same commands.
Without it, a harness that reported every mutation as caught because the
command was broken all along would look perfect.

  python3 -I tools/mutate.py --check     # CI
  python3 -I tools/mutate.py --list
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# label, file, old text, new text, the command that must then FAIL
MUTATIONS = [
    ("a file that does not parse is not reported",
     "tools/zalos/deskdata.py",
     "import argparse", "import argparse\ndef (:",
     ["tools/compilecheck.py", "."]),

    # The fifth class, in the tool it was found in: the check printed FAIL and
    # exited 0, so the runner recorded a failing environment proof as a passing
    # suite.
    #
    # The first version of this mutation changed `sys.exit(1)` to `sys.exit(0)`
    # and SURVIVED — correctly, and the reason is worth keeping. On a healthy
    # tree every check passes, so the failure exit is never reached and editing
    # it changes nothing observable. A mutation on a branch that does not
    # execute tests nothing. To see the exit code matter, the check has to fail
    # first, so this mutation does both: it breaks the reference value AND
    # removes the failure exit. If the suite stays green with a wrong
    # Schwarzschild radius, the fifth class is back.
    ("a FAIL that exits 0 (the fifth class)",
     "tools/awaken_check.py",
     'chk("Schwarzschild radius, Sun", rs, 2.953, 1e-3, " km")',
     'chk("Schwarzschild radius, Sun", rs, 9.999, 1e-3, " km")\n'
     'import sys as _s; _s.exit = lambda *a, **k: None',
     ["tools/exitcheck.py"]),

    ("the judge's threshold is unguarded",
     "tools/bench.py",
     "elif p > 0.05:", "elif p > 0.95:",
     ["tools/bench/test_bench.py"]),

    ("a candidate may omit a frozen baseline case",
     "tools/bench.py",
     "    elif dropped_from_baseline:", "    elif False and dropped_from_baseline:",
     ["tools/bench/test_bench.py"]),

    ("withdrawing scored cells reads as an improvement",
     "tools/bench.py",
     "    elif withdrawn_cells:", "    elif False and withdrawn_cells:",
     ["tools/bench/test_bench.py"]),

    ("the noise floor is hard-coded instead of derived",
     "tools/bench.py",
     "MIN_EFFECT = 1.0 / len(CRITERIA)", "MIN_EFFECT = 0.01",
     ["tools/bench/test_bench.py"]),

    ("a resolution can be written twice",
     "tools/zalos/ledger.py",
     "WHERE id=? AND outcome IS NULL", "WHERE id=?",
     ["tools/zalos/test_zalos.py"]),

    ("a parent cycle hides the budget cap",
     "tools/orchestra.py",
     "    roots = [t for t in by_id.values() if not t.get(\"parent\")]",
     "    roots = []",
     ["tools/autogenesis/test_autogenesis.py"]),

    ("a stop during synthesis still records a DECISION",
     "tools/zalos/zal.py",
     "                # re-checked AFTER the synthesis call, not only before it\n                if not halted():",
     "                if True:",
     ["tools/zalos/test_zalos.py"]),

    ("an empty database looks like a working desktop",
     "tools/zalos/deskdata.py",
     '"empty": not missions,', '"empty": False,',
     ["tools/zalos/deskdata.py", "--selftest"]),

    ("the render marker prints on an empty model",
     "tools/zalos/deskmarker.py",
     '    if v["empty"]:', "    if False:",
     ["tools/zalos/deskmarker.py", "--selftest"]),

    # Renaming a label was the first version of this mutation and it SURVIVED,
    # correctly: the count is of `run ` lines, so a rename changes nothing and
    # the mutation was wrong, not the check. Removing a suite is the real
    # drift, and the published figures must then disagree with the runner.
    ("the suite count drifts from what is published",
     "tools/run_all_tests.sh",
     'run "desktop data layer"', '# removed: run "desktop data layer"',
     ["tools/claimcheck.py", "--only", "counts"]),

    # --- the four an independent review found, each one reintroduced. ---

    # The marker read the DATABASE and claimed a SCREEN: a window handed an
    # empty model over a healthy database produced the success marker. Putting
    # the window check back behind `if False` is that exact defect.
    ("the render marker vouches for a window it never looked at",
     "tools/zalos/deskmarker.py",
     "    if not rows:", "    if False:",
     ["tools/zalos/deskmarker.py", "--selftest"]),
    ("and the marker stops naming which source it had",
     "tools/zalos/deskmarker.py",
     'f"proposals={on_screen[\'proposals\']} source=window"), True',
     'f"proposals={on_screen[\'proposals\']}"), True',
     ["tools/zalos/deskmarker.py", "--selftest"]),

    # The scanner lost the key SIZE on PKCS#1 by returning from the label.
    # RSA stays critical either way, so only a test that compares the NUMBER
    # catches this -- which is the point: a client prioritising a migration
    # reads the number.
    ("the scanner reads RSA from the label and loses the key size",
     "tools/dezh/dezhscan.py",
     '        return "RSA", _rsa_modulus_bits(body)', '        return "RSA", None',
     ["tools/dezh/dezhscan.py", "--selftest"]),
    # And the regex that read 2048 and 4096 and missed 1024.
    ("the modulus reader only handles two-byte lengths again",
     "tools/dezh/dezhscan.py",
     "    return b if b >= 256 else None", "    return b if b >= 2000 else None",
     ["tools/dezh/dezhscan.py", "--selftest"]),

    # Routing read a quoted string as the operation requested, and spent the
    # allowance translating the word "delete".
    # Seven formats and paths a 2026-12-05 review found reported CLEAN, each
    # holding a quantum-vulnerable key, each now a mutation.
    ("the scanner cannot read ssh-keygen's default key format again",
     "tools/dezh/dezhscan.py",
     '    if lab == "OPENSSH PRIVATE KEY":', "    if False:",
     ["tools/dezh/dezhscan.py", "--selftest"]),
    ("SSH keys are only found at the start of a line again",
     "tools/dezh/dezhscan.py",
     "    m = _SSH_PUB.search(line)", "    m = _SSH_PUB.match(line.strip())",
     ["tools/dezh/dezhscan.py", "--selftest"]),
    ("a key with no PEM armour is invisible again",
     "tools/dezh/dezhscan.py",
     "    if not findings and _is_whole_der(data):", "    if False:",
     ["tools/dezh/dezhscan.py", "--selftest"]),
    ("an encrypted key is reported as nothing again",
     "tools/dezh/dezhscan.py",
     '        if label == "ENCRYPTED PRIVATE KEY":', "        if False:",
     ["tools/dezh/dezhscan.py", "--selftest"]),
    ("only the first 4 MB of a scanned file is read again",
     "tools/dezh/dezhscan.py",
     "            data = fh.read(limit + 1)", "            data = fh.read(4_000_000)",
     ["tools/dezh/dezhscan.py", "--selftest"]),
    ("an unreadable file counts as scanned and clean again",
     "tools/dezh/dezhscan.py",
     "            if errors:", "            if False:",
     ["tools/dezh/dezhscan.py", "--selftest"]),
    ("a run that examined nothing exits as clean again",
     "tools/dezh/dezhscan.py",
     '    if skipped or any(f.get("severity") == "unknown" for f in found):',
     "    if False:",
     ["tools/dezh/dezhscan.py", "--selftest"]),
    ("routing reads quoted text as the request again",
     "tools/offload.py",
     "    t = _requested_operation(task).lower()", "    t = task.lower()",
     ["tools/offload.py", "--selftest"]),
    # And every Persian sentence fell through to the most expensive tier.
    ("the router stops reading the language the project is written in",
     "tools/offload.py",
     "    for phrases, tier in RULES_FA:", "    for phrases, tier in []:",
     ["tools/offload.py", "--selftest"]),

    # The build asked the HOST whether the image's user existed.
    ("the build checks the wrong system for the session user",
     "tools/liveiso/deskwiring.py",
     '    say("and the autologin user is one that exists",\n'
     '        au is not None and au in users,',
     '    say("and the autologin user is one that exists",\n'
     '        au is not None,',
     ["tools/liveiso/deskwiring.py", "--selftest"]),
    # And told an unprivileged user to write into a root-owned directory.
    ("the marker is written somewhere the session user cannot write",
     "tools/liveiso/deskwiring.py",
     '        parent in dirs and dirs[parent] == "zal",',
     '        True,',
     ["tools/liveiso/deskwiring.py", "--selftest"]),
    # The desk shipped without PyQt6, and the only check on the app was that
    # its FILE existed. Both halves, as they were:
    ("the desk image drops the Qt binding its window imports",
     "tools/liveiso/build_debian_live.sh",
     ",python3-pyqt6.qtqml", "",
     ["tools/liveiso/deskwiring.py", "--selftest"]),
    ("the image check trusts the app's file instead of its imports",
     "tools/liveiso/deskwiring.py",
     "        bool(py) and not absent,", "        True,",
     ["tools/liveiso/deskwiring.py", "--selftest"]),
    # And asked the HOST, a second time, what the image boots to: realpath
    # followed default.target's absolute link into the build host's /lib.
    # Passed on a Linux host by luck, failed a correct image on a Mac.
    ("the boot target is read from the build host, not the image",
     "tools/liveiso/deskwiring.py",
     '    real = _resolve_in_root(root, "/etc/systemd/system/default.target")',
     '    real = os.path.realpath(os.path.join(root, "etc/systemd/system/default.target"))\n'
     '    real = real if os.path.exists(real) else None',
     ["tools/liveiso/deskwiring.py", "--selftest"]),

    # The runner itself. Reinstating the substring match means a suite that
    # FAILED while printing the word SKIP is counted as neither -- in the
    # one instrument every other claim here is read through.
    ("the runner decides SKIP by matching text in the output again",
     "tools/run_all_tests.sh",
     '  elif [ "$rc" = 77 ]; then',
     '  elif case "$out" in *"SKIP"*) true;; *) false;; esac; then',
     ["tools/runnercheck.py", "--selftest"]),
    # And a tool that reports a skip as a success.
    ("a scanner with no openssl reports PASS having scanned nothing",
     "tools/dezh/dezhscan.py",
     'generated"), 77', 'generated"), 0',
     ["tools/dezh/dezhscan.py", "--selftest"]),

    # --- found by a run on another machine, on main. ---

    # The verdict calls were outside every try, under a comment promising a
    # terminal event in every path. A model that died mid-verdict produced
    # ZERO, and the completed agents' work went out with the exception.
    ("a model that dies on the verdict ends the mission with no record",
     "tools/zalos/zal.py",
     "        except BaseException as exc:", "        except ValueError as exc:",
     ["tools/zalos/test_zalos.py"]),
    # And the sibling of the dezhscan skip bug, in skillcheck.
    ("skillcheck with no PyYAML reports PASS having read no skill",
     "tools/skillcheck.py", "    return 77", "    return 0",
     ["tools/skillcheck.py", "--selftest"]),
    # And the pixel check that silently became a pass.
    ("the logo pixel check reads a clean pass when it cannot open a file",
     "tools/brandcheck.py", "        return None\n    out = []",
     "        return []\n    out = []",
     ["tools/brandcheck.py", "--selftest"]),
]


def run(cmd, cwd):
    """A command is a Python module by default; prefix "sh:" to run it as is."""
    argv = cmd[1:] if cmd and cmd[0] == "sh:" else [sys.executable, "-I"] + cmd
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                          timeout=1800)


def check(only=None) -> int:
    work = tempfile.mkdtemp(prefix="mutate-")
    tree = os.path.join(work, "tree")
    shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc", "node_modules"))

    survivors, broken, n = [], [], 0
    print("control: the unmutated tree must pass every command below")
    seen = []
    for label, path, old, new, cmd in MUTATIONS:
        if only and only not in label:
            continue
        key = tuple(cmd)
        if key in seen:
            continue
        seen.append(key)
        r = run(cmd, tree)
        state = "ok" if r.returncode == 0 else "ALREADY FAILING"
        if r.returncode != 0:
            broken.append(" ".join(cmd))
        print(f"  {state:15s} {' '.join(cmd)}")
    if broken:
        print("\nthe control failed: these commands do not pass on a clean tree,")
        print("so nothing below would mean anything. Fix them first:")
        for b in broken:
            print(f"  {b}")
        return 1

    print("\nmutations, each of which the suite must catch")
    for label, path, old, new, cmd in MUTATIONS:
        if only and only not in label:
            continue
        n += 1
        full = os.path.join(tree, path)
        original = open(full, encoding="utf-8").read()
        if old not in original:
            print(f"  STALE   {label}")
            print(f"          the text this mutation edits is gone from {path};")
            print(f"          the defect may be fixed differently now — update me")
            survivors.append(label)
            continue
        open(full, "w", encoding="utf-8").write(original.replace(old, new, 1))
        try:
            r = run(cmd, tree)
            caught = r.returncode != 0
            print(f"  {'caught ' if caught else 'SURVIVED'} {label}")
            if not caught:
                print(f"          `{' '.join(cmd)}` still exits 0 with this edit in place")
                survivors.append(label)
        finally:
            open(full, "w", encoding="utf-8").write(original)

    print()
    print(f"{n - len(survivors)}/{n} mutations caught")
    if survivors:
        print("\nA surviving mutation is a hole in the suite, not a passing build.")
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--only", help="run only mutations whose label contains this")
    a = ap.parse_args()
    if a.list:
        for label, path, _, _, cmd in MUTATIONS:
            print(f"{label}\n    {path}  ->  {' '.join(cmd)}")
        return 0
    return check(a.only)


if __name__ == "__main__":
    sys.exit(main())
