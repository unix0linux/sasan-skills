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
import re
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
    # Its test read /bin/ls, so on a Mac it failed whatever kaveh did and on
    # Linux it passed whatever kaveh did with anything but the host binary.
    ("ELF is no longer recognised, and only a Linux host would notice",
     "tools/kaveh.py",
     '(b"\\x7fELF", "ELF"', '(b"\\x7fELX", "ELF"',
     ["tools/kaveh_t/test_kaveh.py"]),
    # Two checks that reported SKIP, silently, for a defect rather than for a
    # missing precondition. Found on the first run with every package present.
    ("a status tool that crashes reads as a skip again",
     "tools/claimcheck.py",
     "        if rc == 77:\n            return {\"name\": \"organ count: README vs zalcore.py\",",
     "        if True:\n            return {\"name\": \"organ count: README vs zalcore.py\",",
     ["tools/claimcheck/test_claimcheck.py"]),
    # Caught where the suite runs without root, which is CI and every laptop;
    # as root the directory can be created, which is how this hid.
    ("zalcore --status needs root to write before it reads again",
     "tools/zalos/zalcore.py",
     "    if a.status: return 0 if status()[0] else 1\n    os.makedirs(STATE, exist_ok=True)",
     "    os.makedirs(\"/var/lib/zal\", exist_ok=True)\n"
     "    if a.status: return 0 if status()[0] else 1",
     ["tools/claimcheck/test_claimcheck.py"]),
    ("a skill without its endpoint lists is skipped instead of failed again",
     "tools/claimcheck.py",
     "    if missing:\n        return {\"name\": label, \"ok\": False,",
     "    if missing:\n        return {\"name\": label, \"skipped\": \"no list\",",
     ["tools/claimcheck/test_claimcheck.py"]),
    ("the endpoint lists are no longer compared with what libcheck calls",
     "tools/claimcheck.py",
     "\"ok\": not parts,", "\"ok\": True,",
     ["tools/claimcheck/test_claimcheck.py"]),
    # brandcheck's own test of this was vacuous with Pillow present and
    # failed the correct behaviour without it, so until 2026-12-07 nothing
    # could catch the blindness going silent again.
    ("pictures that were never opened pass as checked again",
     "tools/brandcheck.py",
     '        unlooked.append("the marks themselves were not opened: Pillow is not "',
     '        [].append("the marks themselves were not opened: Pillow is not "',
     ["tools/brandcheck.py", "--selftest"]),
    # test_guards skipped every test file, and test_kaveh.py held four
    # subprocess calls with no timeout that nothing ever flagged.
    ("a test file may block forever again, unseen by the timeout guard",
     "tools/kaveh_t/test_kaveh.py",
     '["ldd", "/bin/ls"], capture_output=True, text=True, timeout=60)',
     '["ldd", "/bin/ls"], capture_output=True, text=True)',
     ["tools/guards/test_guards.py"]),
    # Codex, 2026-12-06: a run killed by SIGTERM (-15) was reported caught.
    ("a mutant killed by a signal is counted as caught again",
     "tools/mutate.py",
     "    if r.returncode < 0:\n        # Killed by a signal",
     "    if False:\n        # Killed by a signal",
     ["tools/mutate.py", "--selftest"]),
    # The privacy firewall, 2026-12-07. Five defects that a review found by
    # reading and tools/liveiso/torwallcheck.py reproduced by running the script.
    ("IPv6 leaves the privacy image with no rule again",
     "tools/liveiso/build_debian_live.sh",
     "if ip6tables -P OUTPUT DROP 2>/dev/null && ip6tables -P INPUT DROP 2>/dev/null",
     "if false && ip6tables -P OUTPUT DROP 2>/dev/null && ip6tables -P INPUT DROP 2>/dev/null",
     ["tools/liveiso/torwallcheck.py", "--selftest"]),
    ("a missing Tor user lets root out to the open network again",
     "tools/liveiso/build_debian_live.sh",
     "''|0|*[!0-9]*) fail_closed \"no debian-tor user to exempt\" ;;",
     "'') TOR_UID=0 ;;",
     ["tools/liveiso/torwallcheck.py", "--selftest"]),
    (".onion traffic is caught by the LAN exception before it reaches Tor again",
     "tools/liveiso/build_debian_live.sh",
     "iptables -t nat -A OUTPUT -d 10.192.0.0/10 -p tcp --syn -j REDIRECT --to-ports 9040\n",
     "",
     ["tools/liveiso/torwallcheck.py", "--selftest"]),
    ("the LAN is open in the clear by default again",
     "tools/liveiso/build_debian_live.sh",
     'if grep -qw miras.lan "$PROC/cmdline" 2>/dev/null; then',
     "if true; then",
     ["tools/liveiso/torwallcheck.py", "--selftest"]),
    ("the firewall runs after the network is already up again",
     "tools/liveiso/build_debian_live.sh",
     "Before=network-pre.target miras-mac.service\n",
     "After=tor.service network.target\n",
     ["tools/liveiso/torwallcheck.py", "--selftest"]),
    # The message bus's secret filter, 2026-12-07. Each restores one defect of
    # the pattern it replaced.
    ("the bus lets an Anthropic or OpenAI project key through again",
     "tools/asha.py",
     'r"(?<![A-Za-z0-9])sk-(?:ant-|proj-|svcacct-|admin-)?[A-Za-z0-9_-]{16,}"',
     'r"(?<![A-Za-z0-9])sk-[A-Za-z0-9]{16,}"',
     ["tools/asha.py", "--selftest"]),
    ("the bus refuses a sentence for containing the word password again",
     "tools/asha.py",
     '''r"\\b\\s*[:=]\\s*[\\"']?[^\\s\\"',;]{6,}"''',
     'r"\\b"',
     ["tools/asha.py", "--selftest"]),
    ("the error that reports a secret repeats it again",
     "tools/asha.py",
     "found += [what for what, rx in _SHAPES if rx.search(value)]",
     "found += [rx.search(value).group(0) for what, rx in _SHAPES if rx.search(value)]",
     ["tools/asha.py", "--selftest"]),
    # livechat runs two PAID models. Its exits were checked as strings until
    # 2026-12-07, and this first mutation -- the review's own -- passed every
    # one of them.
    ("the stop file and Ctrl-C no longer stop a paid chat",
     "tools/livechat.py",
     '        if stopping["now"] or os.path.exists(STOP):',
     '        if False and (stopping["now"] or os.path.exists(STOP)):',
     ["tools/livechat.py", "selftest"]),
    ("Ctrl-C is caught and ignored by the paid chat",
     "tools/livechat.py",
     '        stopping["now"] = True\n',
     "        pass\n",
     ["tools/livechat.py", "selftest"]),
    ("the paid chat keeps calling after two failures in a row",
     "tools/livechat.py",
     "            if fails >= 2:",
     "            if False:",
     ["tools/livechat.py", "selftest"]),
    # zal.py records every message through asha.py. Until 2026-12-07 a missing
    # asha.py made it accept everything, silently. Both halves, as they were.
    ("zal.py carries on with no validator when asha.py is missing again",
     "tools/zalos/zal.py",
     "except ImportError as _e:\n    raise ImportError(",
     "except ImportError as _e:\n    _asha_validate = None\nif False:\n    raise ImportError(",
     ["tools/zalos/test_zalos.py"]),
    ("no validator reads as every message valid again",
     "tools/zalos/zal.py",
     '        return False, ["no validator is loaded, so this message cannot be accepted"]',
     "        return True, []",
     ["tools/zalos/test_zalos.py"]),
    # A missing package is a precondition, not a failure, and not a pass.
    # awaken_check crashed without astropy until 2026-12-07, which kept CI's
    # no-packages job red on every run and the suite in that job never ran.
    ("a missing package reads as a passing environment proof",
     "tools/awaken_check.py",
     "    sys.exit(77)\n",
     "    sys.exit(0)\n",
     ["tools/exitcheck.py"]),
    # The first real KDE boot drew the window and the marker could not read
    # it: Debian's PyQt6 returns the QML model as a QJSValue.
    ("the marker cannot read a window model that arrives as a QJSValue again",
     "tools/zalos/deskmarker.py",
     "    if callable(to_plain):\n        shown = to_plain()\n",
     "",
     ["tools/zalos/deskmarker.py", "--selftest"]),
    # claimcheck's N/M check, blind to three stale numbers until an agent
    # audit of all 26 skills on 2026-12-07. Both of its blind spots, put back.
    ("a skill naming any root-only tool has every claim skipped again",
     "tools/claimcheck.py",
     "            runnable = [t for t in candidates if not cannot_run(t)]\n",
     "            runnable = [] if any(cannot_run(t) for t in tools_named) else candidates\n",
     ["tools/claimcheck/test_claimcheck.py"]),
    ("`tool.py` (N/M) is not read as a claim again",
     "tools/claimcheck.py",
     "            found.append((m.group(2), m.start(2), _resolve_tool(m.group(1), tools_named)))",
     "            pass",
     ["tools/claimcheck/test_claimcheck.py"]),
    # The install list lived in three places that disagreed. One place now,
    # held to the imports by tools/doctor.py's selftest.
    ("requirements.txt drifts from what the code imports again",
     "requirements.txt",
     "Pillow       # brandcheck: the pixel checks on the logo crops\n",
     "",
     ["tools/doctor.py", "--selftest"]),
    ("an Intel Mac is told to brew install again",
     "tools/doctor.py",
     '        if mac and plat["machine"] == "x86_64":\n            lines.append("# Intel Mac: Homebrew no longer builds these.',
     '        if False:\n            lines.append("# Intel Mac: Homebrew no longer builds these.',
     ["tools/doctor.py", "--selftest"]),
    # This harness, judging itself. Both halves of the old rule: any non-zero
    # exit was "caught", and a mutant was never checked to parse.
    ("a mutant that crashes or skips is counted as caught again",
     "tools/mutate.py",
     "def _verdict(r):\n    if r.returncode == 0:",
     "def _verdict(r):\n    return \"caught\" if r.returncode else \"SURVIVED\"\n"
     "    if r.returncode == 0:",
     ["tools/mutate.py", "--selftest"]),
    ("a mutant that does not parse is run as if it tested something again",
     "tools/mutate.py",
     "    if not meant_not_to_parse and not _parses(path, mutated):\n"
     "        return \"INVALID\"",
     "    if False:\n        return \"INVALID\"",
     ["tools/mutate.py", "--selftest"]),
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
     # Anchored on the line before: "    return 77" alone became ambiguous
     # once the selftest gained its own `return 77 if ...`, and the harness
     # refused it as AMBIGUOUS rather than editing whichever came first.
     "tools/skillcheck.py",
     '          "was never read.")\n    return 77',
     '          "was never read.")\n    return 0',
     ["tools/skillcheck.py", "--selftest"]),
    # A verdict with no path to it. QUANTUM_BROKEN listed X25519 while the
    # OID table held only the signature curves, so a real X25519 keypair
    # scanned as "0 critical", exit 0 -- the key exchange of TLS 1.3,
    # WireGuard and Signal, reported clean.
    ("the scanner advertises a verdict it cannot reach", "tools/dezh/dezhscan.py",
     'b"\\x2b\\x65\\x6e":                         ("X25519", 256),',
     '# removed:                                   ("X25519", 256),',
     ["tools/dezh/dezhscan.py", "--selftest"]),

    # The withdrawn privacy claim. Restoring the words "fail closed" must
    # break something, or the next person to read that unit will trust it
    # again: there are no ip6tables rules in this repository at all, and
    # TOR_UID falls back to root.
    # Retargeted 2026-12-07: the label this edited was withdrawn when the
    # control itself was fixed, and the claim is now true. The intent stands
    # -- "fail closed" must not survive its control -- so it now removes the
    # control under the claim: the old root fallback, with the words kept.
    ("the Tor unit claims to fail closed again",
     "tools/liveiso/build_debian_live.sh",
     'TOR_UID="$(id -u debian-tor 2>/dev/null)"\n',
     'TOR_UID="$(id -u debian-tor 2>/dev/null || echo 0)"\n',
     ["tools/claimcheck.py"]),
    # And the scope of that check: with both IPv6 controls deleted from the
    # build it still passed, because torwallcheck.py and this file name them.
    ("the privacy claim check reads the tests instead of the image again",
     "tools/claimcheck.py",
     '    have_v6 = "ip6tables -P OUTPUT DROP" in wall or "disable_ipv6" in wall',
     '    have_v6 = "ip6tables" in open(__file__).read() + wall',
     ["tools/claimcheck/test_claimcheck.py"]),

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


# The one mutation whose purpose IS a file that does not parse: it checks
# that compilecheck reports it. Every other unparseable mutant tests nothing.
MEANT_NOT_TO_PARSE = {"a file that does not parse is not reported"}

# An uncaught exception ends stderr with "SomeError: message". A unittest
# failure prints tracebacks too, but ends with its own summary, so the
# summary is what separates "the test noticed" from "the program died".
_UNCAUGHT = re.compile(r"(?m)^[A-Za-z_][\w.]*(?:Error|Exception)\b.*\Z")
_UNITTEST_SUMMARY = re.compile(r"(?m)^FAILED \((?:failures|errors)=")


def _parses(path, text):
    if path.endswith(".py"):
        try:
            compile(text, path, "exec")
            return True
        except SyntaxError:
            return False
    if path.endswith(".sh"):
        return subprocess.run(["sh", "-n"], input=text, capture_output=True,
                              text=True, timeout=60).returncode == 0
    return True


def _verdict(r):
    if r.returncode == 0:
        return "SURVIVED"
    if r.returncode == 77:
        return "SKIPPED"          # an unmet precondition noticed nothing
    if r.returncode < 0:
        # Killed by a signal: -15 is SIGTERM, -9 SIGKILL, -11 a segfault. No
        # check ran to its verdict, so nothing was caught. Codex reproduced a
        # SIGTERM'd run being reported as caught: a negative code is non-zero
        # and has no traceback, so it fell through every test above.
        return "CRASHED"
    err = (r.stderr or "").rstrip()
    if ("Traceback (most recent call last):" in err and _UNCAUGHT.search(err)
            and not _UNITTEST_SUMMARY.search(err)):
        return "CRASHED"          # the program died; no test said anything
    return "caught"


def _judge(label, path, old, new, cmd, tree, meant_not_to_parse=False):
    """Apply one mutation in `tree`, run `cmd`, restore, and say what happened.

    Five verdicts, because the old two -- non-zero is caught, zero survived --
    had fewer states than the outcome. Only "caught" is a pass.
    """
    full = os.path.join(tree, path)
    original = open(full, encoding="utf-8").read()
    if old not in original:
        return "STALE"
    if original.count(old) != 1:
        # replace(old, new, 1) edits the FIRST occurrence, which need not be
        # the code meant. Found the hard way: a mutation of this very file
        # edited its own entry in MUTATIONS, two screens above the function
        # it named, and "survived" having changed nothing that runs.
        return "AMBIGUOUS"
    mutated = original.replace(old, new, 1)
    if not meant_not_to_parse and not _parses(path, mutated):
        return "INVALID"
    open(full, "w", encoding="utf-8").write(mutated)
    try:
        return _verdict(run(cmd, tree))
    finally:
        open(full, "w", encoding="utf-8").write(original)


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
        v = _judge(label, path, old, new, cmd, tree,
                   meant_not_to_parse=label in MEANT_NOT_TO_PARSE)
        print(f"  {v:8s} {label}")
        if v != "caught":
            survivors.append(label)
            print("          " + WHY[v].format(path=path, cmd=" ".join(cmd)))

    print()
    print(f"{n - len(survivors)}/{n} mutations caught")
    if survivors:
        print("\nOnly \"caught\" is a pass. A survivor is a hole in the suite; an "
              "invalid, crashed or skipped mutant is a hole in this list.")
        return 1
    return 0


WHY = {
    "STALE": "the text this mutation edits is gone from {path}; the defect may "
             "be fixed differently now -- update me",
    "SURVIVED": "`{cmd}` still exits 0 with this edit in place",
    "INVALID": "the edited {path} does not parse, so the run tests nothing "
               "but the parser -- fix the mutation",
    "CRASHED": "`{cmd}` died with an uncaught exception; no check said FAIL, "
               "so this is not evidence the suite noticed anything",
    "SKIPPED": "`{cmd}` exited 77 (SKIP): a precondition is missing here, and "
               "an unrun check caught nothing",
    "AMBIGUOUS": "the text this mutation edits occurs more than once in {path}; "
                 "make it unique so the edit lands where it is meant",
}


def selftest() -> int:
    """The harness judged, on a toy tree where every verdict is known.

    Written because the harness counted ANY non-zero exit as caught: a
    mutation that only broke the file's syntax was reported "1/1 mutations
    caught", the seventh class -- the right verdict from the wrong cause -- in
    the one tool this project uses to prove its tests can fail.
    """
    ok = []

    def check(name, cond):
        ok.append(bool(cond)); print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    tree = tempfile.mkdtemp(prefix="mutate-selftest-")
    os.makedirs(os.path.join(tree, "tools"))
    with open(os.path.join(tree, "tools", "toy.py"), "w") as fh:
        fh.write("import sys\n"
                 "def double(x):\n    return x * 2\n"
                 "if __name__ == '__main__':\n"
                 "    good = double(2) == 4\n"
                 "    print('PASS' if good else 'FAIL  double(2)')\n"
                 "    sys.exit(0 if good else 1)\n")
    with open(os.path.join(tree, "tools", "test_toy.py"), "w") as fh:
        fh.write("import sys, unittest\nsys.path.insert(0, 'tools')\n"
                 "import toy\n"
                 "class T(unittest.TestCase):\n"
                 "    def test_double(self):\n        self.assertEqual(toy.double(3), 6)\n"
                 "unittest.main()\n")
    toy, ut = ["tools/toy.py"], ["tools/test_toy.py"]
    cases = [
        ("the behaviour changes and the tool says FAIL", "x * 2", "x * 3", toy, "caught"),
        ("a unittest assertion fails, with its traceback", "x * 2", "x * 3", ut, "caught"),
        ("nothing observable changes", "print('PASS' if good else 'FAIL  double(2)')",
         "print('PASS')", toy, "SURVIVED"),
        ("the mutation breaks the file's syntax", "x * 2", "x * (", toy, "INVALID"),
        ("the mutation makes the tool crash on import", "import sys\n",
         "import sys\nimport no_such_module_anywhere\n", toy, "CRASHED"),
        ("the tool reports SKIP", "sys.exit(0 if good else 1)", "sys.exit(77)", toy, "SKIPPED"),
        ("the tool is killed by a signal (Codex: SIGTERM read as caught)",
         "sys.exit(0 if good else 1)",
         "import os, signal; os.kill(os.getpid(), signal.SIGTERM)", toy, "CRASHED"),
        ("the edited text occurs twice, so which one changes is luck",
         "good", "bad", toy, "AMBIGUOUS"),
    ]
    for name, old, new, cmd, want in cases:
        got = _judge(name, "tools/toy.py", old, new, cmd, tree)
        check(f"{name}: {want} (saw {got})", got == want)
    # And the one mutation whose whole point is a file that does not parse:
    # allowed through the syntax gate, judged on what the checker reports.
    got = _judge("toy", "tools/toy.py", "x * 2", "x * (", ["tools/toy.py"], tree,
                 meant_not_to_parse=True)
    check(f"a mutation MEANT not to parse skips the gate (saw {got})", got != "INVALID")
    shutil.rmtree(tree)
    print(f"\n{sum(ok)}/{len(ok)} harness verdicts verified")
    return 0 if all(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--only", help="run only mutations whose label contains this")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.list:
        for label, path, _, _, cmd in MUTATIONS:
            print(f"{label}\n    {path}  ->  {' '.join(cmd)}")
        return 0
    return check(a.only)


if __name__ == "__main__":
    sys.exit(main())
