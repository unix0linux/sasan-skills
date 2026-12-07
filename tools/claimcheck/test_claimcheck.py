#!/usr/bin/env python3
"""Regression test for the suite-count check. Run: python3 -I tools/claimcheck/test_claimcheck.py

The check this guards replaced one that enumerated three phrasings and missed
three stale sites, reporting PASS while three published numbers were wrong. So
a green run proves nothing here; what has to be proved is that each stale site
is *caught*, by name and line number.

Every case runs against a copy of the repository in a temporary directory. The
working tree is never modified: the test stales a line in the copy, points
claimcheck's ROOT at it, and reads what comes back.

Case 6 is the one that matters. The old check would have stopped being wrong
after one fix and still been wrong twice, so the test asserts that three
simultaneous stale sites are reported as three, not as one.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  PASS  " if cond else "  FAIL  ") + name
          + (f"\n          {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def load_against(root: str):
    """A fresh claimcheck whose ROOT is the copy, so the real repo is untouched."""
    spec = importlib.util.spec_from_file_location(
        "cc_" + os.path.basename(root), os.path.join(REPO, "tools", "claimcheck.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = root
    return mod


def copy_repo(dst: str) -> None:
    for rel in ("README.md", "PROFILE.md", "tools/run_all_tests.sh",
                ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
        src = os.path.join(REPO, rel)
        if not os.path.exists(src):
            continue
        out = os.path.join(dst, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy2(src, out)


def stale(root: str, rel: str, old: str, new: str) -> int:
    """Replace a phrase in the copy and return the line number it landed on."""
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as fh:
        lines = fh.readlines()
    for i, line in enumerate(lines):
        if old in line:
            lines[i] = line.replace(old, new)
            with open(path, "w", encoding="utf-8") as fh:
                fh.writelines(lines)
            return i + 1
    raise AssertionError(f"{old!r} not present in {rel}; the test is out of date")


def run(root: str) -> dict:
    return load_against(root).check_counts()


def case(label: str, mutate, expect_fail: bool, must_name: list[str] | None = None,
         exact_sites: int | None = None) -> None:
    with tempfile.TemporaryDirectory() as td:
        copy_repo(td)
        note = mutate(td) or ""
        res = run(td)
        failed = not res["ok"]
        if failed != expect_fail:
            check(label, False,
                  f"expected {'FAIL' if expect_fail else 'PASS'}, got "
                  f"{'FAIL' if failed else 'PASS'}: {res['detail'][:200]}")
            return
        if must_name:
            missing = [m for m in must_name if m not in res["detail"]]
            if missing:
                check(label, False, f"did not name {missing} in: {res['detail'][:240]}")
                return
        if exact_sites is not None:
            n = res["detail"].count(" says ")
            if n != exact_sites:
                check(label, False,
                      f"named {n} site(s), expected {exact_sites}: {res['detail'][:240]}")
                return
        check(label + (f" — {note}" if note else ""), True)


def main() -> int:
    print("claimcheck — suite count, by injection")

    def inject(rel, old, new):
        def f(td):
            ln = stale(td, rel, old, new)
            return f"{rel}:{ln}"
        return f

    with tempfile.TemporaryDirectory() as td:
        copy_repo(td)
        real = len(re.findall(r"^run\s+\"", open(os.path.join(td, "tools/run_all_tests.sh"),
                                                 encoding="utf-8").read(), re.M))
    wrong = real - 5
    fa_wrong = str(wrong).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    fa_real = str(real).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

    # 1-3: the three sites the previous implementation was blind to.
    case("1. README.md:11 staled is caught, with its line number",
         inject("README.md", f" {real} test suites, one", f" {wrong} test suites, one"),
         True, must_name=["README.md:"])

    case("2. README.md:142 staled is caught (different phrasing)",
         inject("README.md", f"one command, {real} suites", f"one command, {wrong} suites"),
         True, must_name=["README.md:"])

    case("3. PROFILE.md Persian line with Persian-Indic digits is caught",
         inject("PROFILE.md", f"با {fa_real} مجموعه", f"با {fa_wrong} مجموعه"),
         True, must_name=["PROFILE.md:"])

    case("4. the English PROFILE line stays covered",
         inject("PROFILE.md", f"**{real} runnable test suites**",
                f"**{wrong} runnable test suites**"),
         True, must_name=["PROFILE.md:"])

    # The word form is derived from the runner too. Hard-coding "Twenty-nine"
    # here would be the very defect this file exists to catch, and it was:
    # the first version of this case broke the moment the count moved to 30.
    cc = load_against(REPO)
    word = {v: k for k, v in cc.NUMBER_WORDS.items()}
    real_word, wrong_word = word.get(real), word.get(wrong)
    if real_word and wrong_word:
        case("5. the number-word path in a manifest is caught",
             inject(".claude-plugin/plugin.json",
                    f"{real_word.capitalize()} runnable test suites",
                    f"{wrong_word.capitalize()} runnable test suites"),
             True, must_name=[".claude-plugin/plugin.json:"])
    else:
        check(f"5. number-word path — skipped, no word for {real} or {wrong}", True)

    # 6: the decisive one — three at once must be reported as three.
    def three(td):
        stale(td, "README.md", f" {real} test suites, one", f" {wrong} test suites, one")
        stale(td, "README.md", f"one command, {real} suites", f"one command, {wrong} suites")
        stale(td, "PROFILE.md", f"با {fa_real} مجموعه", f"با {fa_wrong} مجموعه")
        return "all three at once"
    case("6. three stale sites are reported as three, not one", three, True,
         must_name=["README.md:", "PROFILE.md:"], exact_sites=3)

    # 7: a clean tree must pass, or a failure elsewhere means nothing.
    case("7. the untouched repository passes", lambda td: None, False)

    # 8: a phrasing nobody anticipated must fail by default.
    case("8. a phrasing invented today is caught, with no pattern added for it",
         inject("README.md", "## نصب / Install",
                f"## نصب / Install\n\nShipped with {wrong} verification suites in total.\n"),
         True, must_name=["README.md:"])

    # 9: the runner is the source of truth, not a second constant.
    def add_run(td):
        path = os.path.join(td, "tools", "run_all_tests.sh")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write('run "an extra suite"              $PY -I /dev/null\n')
        return "runner grew by one"
    case("9. adding a run line to the runner makes every claim stale", add_run, True)

    # 10: an exemption must be written down, never assumed.
    def exempt(td):
        stale(td, "README.md", f" {real} test suites, one",
              f" {wrong} test suites, one  <!-- claimcheck:historical -->")
        return "marked historical"
    case("10. a line marked claimcheck:historical is excused", exempt, False)

    # 11-14: the counterexamples Codex found in review of PR #2. Two were false
    # negatives that refuted case 8's claim outright, and one was the false
    # positive predicted but not then demonstrated.
    cc2 = load_against(REPO)

    def scan(text: str):
        out = []
        for rx in (cc2.SUITE_EN, cc2.SUITE_EN_AFTER, cc2.SUITE_FA, cc2.SUITE_FA_AFTER):
            for m in rx.finditer(text):
                v = cc2._value(m.group("n"))
                if v is not None:
                    out.append(v)
        return out

    check("11. a subset instruction is NOT counted as a total (Codex 1)",
          scan("Run 2 selected test suites while iterating.") == [],
          f"flagged: {scan('Run 2 selected test suites while iterating.')}")
    check("12. a total stated with the number last is caught (Codex 2)",
          29 in scan("The total number of test suites is 29."),
          f"got: {scan('The total number of test suites is 29.')}")
    check("13. a number-word past the old hand-written list is caught (Codex 3)",
          36 in scan("Thirty-six runnable test suites back the claims."),
          f"got: {scan('Thirty-six runnable test suites back the claims.')}")
    check("14. Persian with the number last is caught",
          29 in scan("\u0634\u0645\u0627\u0631 \u0645\u062c\u0645\u0648\u0639\u0647\u200c\u0647\u0627\u06cc \u0622\u0632\u0645\u0648\u0646 \u06f2\u06f9 \u0627\u0633\u062a"),
          "the after-form did not match")
    # 16-18: Codex's second round. All three reproduced on dcc9496.
    check("16. a subset word that is not the first word still disqualifies (Codex 4)",
          scan("Run 2 locally selected test suites.") == [],
          f"flagged: {scan('Run 2 locally selected test suites.')}")
    check("17. a total written with = is caught (Codex 5)",
          29 in scan("Test suites = 29."), f"got: {scan('Test suites = 29.')}")
    check("18. a spaced compound number-word reads as 21, not 20 (Codex 6)",
          scan("Twenty one runnable test suites.") == [21],
          f"got: {scan('Twenty one runnable test suites.')} — reporting a wrong "
          f"number confidently is worse than missing the claim")

    # the ordinary forms must survive the narrowing
    for txt, want in (("30 test suites", 30), ("Thirty runnable test suites", 30),
                      ("\u0628\u0627 \u06f3\u06f0 \u0645\u062c\u0645\u0648\u0639\u0647\u200c\u06cc \u0622\u0632\u0645\u0648\u0646", 30)):
        check(f"15. the ordinary form still matches: {txt[:28]!r}", want in scan(txt),
              f"got: {scan(txt)}")

    # 19-26: the two SKIPs found on 2026-12-05, both silent. A SKIP is for a
    # missing precondition; a tool that CRASHED, or a skill that no longer
    # carries the list it says is checked, is a finding, not a precondition.
    def fake_core(root, body):
        p = os.path.join(root, "tools", "zalos", "zalcore.py")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write("import sys\n" + body)

    d = tempfile.mkdtemp(); copy_repo(d)
    fake_core(d, "raise PermissionError(13, 'Permission denied', '/var/lib/zal')\n")
    r = load_against(d).check_organs()
    check("19. a status tool that CRASHES is a failure, not a skip",
          "skipped" not in r and r.get("ok") is False, f"got: {r}")
    fake_core(d, "print('SKIP: no state'); sys.exit(77)\n")
    r = load_against(d).check_organs()
    check("20. a status tool that exits 77 is still a skip", "skipped" in r, f"got: {r}")
    fake_core(d, "print('  3/4 organs active')\n")
    rd = os.path.join(d, "README.md")
    txt = re.sub(r"(organs that exist\s*—\s*)\d+/\d+", r"\g<1>3/4", open(rd).read())
    open(rd, "w").write(txt)
    r = load_against(d).check_organs()
    check("21. and a matching count passes", r.get("ok") is True, f"got: {r}")
    shutil.rmtree(d)

    r = load_against(REPO).check_organs()
    check("22. the real zalcore --status runs without root and is checked",
          "skipped" not in r and r.get("ok") is True, f"got: {r}")

    def lib_root(skill_edit=None, lib_edit=None):
        root = tempfile.mkdtemp()
        for rel in ("skills/sasan-world-libraries/SKILL.md", "tools/libcheck.py"):
            out = os.path.join(root, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            text = open(os.path.join(REPO, rel), encoding="utf-8").read()
            edit = skill_edit if rel.endswith(".md") else lib_edit
            if edit:
                assert text.count(edit[0]) == 1, edit[0]
                text = text.replace(*edit)
            open(out, "w", encoding="utf-8").write(text)
        return root

    r = load_against(lib_root()).check_endpoints()
    check("23. the endpoint lists match the endpoints libcheck calls, "
          "with no network", "skipped" not in r and r.get("ok") is True, f"got: {r}")
    r = load_against(lib_root(skill_edit=("Europeana, DOAJ", "DOAJ"))).check_endpoints()
    check("24. an endpoint dropped from the skill's list is caught",
          r.get("ok") is False, f"got: {r}")
    r = load_against(lib_root(skill_edit=("The list:", "Those are:"))).check_endpoints()
    check("25. a skill that no longer carries the list FAILS rather than skipping",
          "skipped" not in r and r.get("ok") is False, f"got: {r}")
    r = load_against(lib_root(lib_edit=(
        ' ("ClinicalTrials v2",',
        ' ("Zenodo", "https://zenodo.org/api/records?q=x&size=1", "hits"),\n'
        ' ("ClinicalTrials v2",'))).check_endpoints()
    check("26. an endpoint libcheck calls and the skill never names is caught",
          r.get("ok") is False, f"got: {r}")

    # 27-28: the privacy-claim check reads the IMAGE's firewall, not the
    # repository. With both IPv6 controls deleted from the build it used to
    # pass, because torwallcheck.py and mutate.py name them.
    r = load_against(REPO).check_security_claims()
    check("27. the real build's privacy claims are backed by its rules",
          r.get("ok") is True, f"got: {r}")
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "tools", "liveiso"))
    build = open(os.path.join(REPO, "tools/liveiso/build_debian_live.sh"), encoding="utf-8").read()
    stripped = re.sub(r"(?m)^.*(ip6tables|disable_ipv6).*\n", "", build)
    open(os.path.join(d, "tools/liveiso/build_debian_live.sh"), "w", encoding="utf-8").write(stripped)
    open(os.path.join(d, "tools/liveiso/torwallcheck.py"), "w").write("# ip6tables -P OUTPUT DROP, disable_ipv6\n")
    r = load_against(d).check_security_claims()
    check("28. 'fail closed' over an image with no IPv6 control fails, "
          "however many OTHER files name the control",
          r.get("ok") is False, f"got: {r}")
    shutil.rmtree(d)

    # 29-31: the N/M re-derivation check, found blind on 2026-12-07 by an
    # agent audit of all 26 skills. It skipped EVERY claim in a skill that so
    # much as named a root-only tool (skill-forge mentions verify.py as
    # history: its 7/7 was never checked, the tool prints 9/9), and it only
    # saw an N/M with "verified" within 40 characters after it (zal-os writes
    # `deskmarker.py` (12/12); the tool prints 26/26).
    def nm_root(skill_text, tool_text):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "skills", "demo"))
        os.makedirs(os.path.join(root, "tools", "liveiso"))
        open(os.path.join(root, "skills", "demo", "SKILL.md"), "w").write(skill_text)
        open(os.path.join(root, "tools", "demo_tool.py"), "w").write(tool_text)
        open(os.path.join(root, "tools", "liveiso", "verify.py"), "w").write("import sys; sys.exit(77)\n")
        return root
    prints_9 = 'print("9/9 rules verified")\n'
    r = load_against(nm_root("Run `tools/demo_tool.py`. **7/7 rules verified.** It once needed "
                             "`tools/liveiso/verify.py`, which is history.\n", prints_9)).check_unsourced()
    check("29. a stale N/M is caught even when the skill also names a root-only tool",
          r.get("ok") is False and "7/7" in r.get("detail", ""), f"got: {r}")
    r = load_against(nm_root("Tested apart: `tools/demo_tool.py` (7/7). Nothing else.\n",
                             prints_9)).check_unsourced()
    check("30. a stale N/M written as `tool.py` (N/M), with no 'verified', is caught",
          r.get("ok") is False and "7/7" in r.get("detail", ""), f"got: {r}")
    r = load_against(nm_root("Tested apart: `tools/demo_tool.py` (9/9). **9/9 rules verified.**\n",
                             prints_9)).check_unsourced()
    check("31. and a current one in both forms passes", r.get("ok") is True, f"got: {r}")

    print()
    if FAILS:
        print(f"{len(FAILS)} failed: " + ", ".join(FAILS))
        return 1
    print("all claimcheck regression cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
