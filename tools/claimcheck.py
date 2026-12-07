#!/usr/bin/env python3
"""claimcheck.py — catch the drift that a headline count hides.

`skillcheck.py` verifies that a skill names a tool. `inventory.py` reads
"12/15 verified" out of the prose and believes it. Neither runs the tool. On
2026-11-29 that gap was live: `sasan-world-libraries` listed Semantic Scholar
as verified and Library of Congress as unreachable, while a real run of
`libcheck.py` returned 429 for Semantic Scholar and 200 for Library of
Congress. Two rows had swapped and the total stayed 12/15, so every existing
check passed and nothing noticed.

The lesson is that a stable number is not a stable claim. This tool therefore
compares **membership**, not totals: it runs the tool a skill cites, reads the
set of things the skill says passed, and fails when the two sets differ — even
when they are the same size.

It checks what it can actually run, and says what it skipped rather than
counting a skip as a pass.

    python3 -I tools/claimcheck.py                 # all checks
    python3 -I tools/claimcheck.py --only counts   # one family
    python3 -I tools/claimcheck.py --selftest      # no network
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def run(args: list[str], timeout: int = 420) -> tuple[int, str]:
    try:
        p = subprocess.run([sys.executable, "-I"] + args, cwd=ROOT,
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 124, f"{type(exc).__name__}: {exc}"
    return p.returncode, (p.stdout or "") + (p.stderr or "")


# --- the comparison that matters ---------------------------------------------
def compare_sets(claimed: set[str], actual: set[str]) -> tuple[bool, str]:
    """Equal sets pass. Equal sizes with different members must not."""
    missing = sorted(claimed - actual)   # the skill says it works; it does not
    extra = sorted(actual - claimed)     # it works; the skill does not say so
    if not missing and not extra:
        return True, f"{len(claimed)} members match"
    parts = []
    if missing:
        parts.append("claimed but failing: " + ", ".join(missing))
    if extra:
        parts.append("passing but undocumented: " + ", ".join(extra))
    same = " (and the totals are identical, which is how this hid)" \
        if len(claimed) == len(actual) else ""
    return False, "; ".join(parts) + same


# --- check 1: the library endpoint table -------------------------------------
# Names as libcheck.py prints them, mapped to the names the skill writes.
ALIASES = {
    "openalex works": "openalex", "crossref works": "crossref",
    "arxiv api": "arxiv", "open library search": "open library",
    "internet archive": "internet archive", "gutendex (gutenberg)": "gutendex",
    "semantic scholar": "semantic scholar", "hathitrust bib": "hathitrust",
    "wikidata sparql": "wikidata", "europeana record": "europeana",
    "library of congress": "library of congress", "gallica sru (bnf)": "gallica",
    "doaj articles": "doaj", "pubmed esearch": "pubmed",
    "clinicaltrials v2": "clinicaltrials",
}


def check_endpoints() -> dict:
    """The skill's endpoint lists against the endpoints libcheck.py CALLS.

    This used to compare the skill's "stable" list against a LIVE run, and a
    2026-12-05 measurement showed why that cannot be a gate: over 14 runs on
    one day Crossref returned 429 twice and two endpoints failed 6 of 6.
    Membership is the network's, not the repository's. That commit rewrote
    the skill as variance and dropped the "**Stable ...**" header, and from
    then on this check found nothing to read and reported SKIP, silently,
    while the skill still said "claimcheck enforces this".

    What CAN be checked deterministically, offline, in milliseconds: that the
    two lists the skill publishes name exactly the endpoints the tool calls,
    no more and no fewer, and that the counts in its header match the lists.
    A skill that no longer carries the lists fails; it is not a precondition.
    """
    label = "library endpoints: the skill's lists vs what libcheck.py calls"
    import ast
    try:
        tree = ast.parse(read("tools/libcheck.py"))
        table = next(n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
                     and any(getattr(t, "id", "") == "ENDPOINTS" for t in n.targets))
        # literal_eval, not .value: a string node is ast.Str with .s before
        # 3.8, and the first version of this crashed there.
        called = {ALIASES.get(row[0].lower(), row[0].lower())
                  for row in ast.literal_eval(table)}
    except (OSError, SyntaxError, StopIteration, AttributeError, ValueError) as e:
        return {"name": label, "ok": False,
                "detail": f"could not read ENDPOINTS from tools/libcheck.py: {e}"}

    body = read("skills/sasan-world-libraries/SKILL.md")

    def names(pattern):
        m = re.search(pattern, body)
        if not m:
            return None
        out = set()
        for raw in m.group("list").split(","):
            n = raw.strip().rstrip(".").lower()
            n = re.sub(r"\s*(bib api|e-utilities|sparql|\.gov v2)$", "", n).strip()
            if n:
                out.add(ALIASES.get(n, n))
        return out

    head = re.search(r"\*\*Mostly reliable[^(]*\((?P<n>\d+)/(?P<total>\d+)\)", body)
    reliable = names(r"(?m)The list:\s*(?P<list>.+)$")
    volatile = names(r"\*\*Intermittent[^:]*:\*\*(?P<list>.+?)\n")
    missing = [what for what, got in (("the '**Mostly reliable ... (n/total)' header", head),
                                      ("the 'The list:' line", reliable),
                                      ("the '**Intermittent ...:**' line", volatile))
               if not got]
    if missing:
        return {"name": label, "ok": False,
                "detail": "the skill no longer carries " + ", ".join(missing)
                          + "; it still says claimcheck checks them"}
    if reliable & volatile:
        return {"name": label, "ok": False,
                "detail": "named as both reliable and intermittent: "
                          + ", ".join(sorted(reliable & volatile))}
    if len(reliable) != int(head.group("n")) or \
            len(reliable) + len(volatile) != int(head.group("total")):
        return {"name": label, "ok": False,
                "detail": f"the header says {head.group('n')}/{head.group('total')}; "
                          f"the lists name {len(reliable)} reliable and "
                          f"{len(volatile)} intermittent"}
    named = reliable | volatile
    parts = []
    if named - called:
        parts.append("named in the skill, never called: " + ", ".join(sorted(named - called)))
    if called - named:
        parts.append("called by libcheck, never named: " + ", ".join(sorted(called - named)))
    return {"name": f"{label} ({len(called)} called)", "ok": not parts,
            "detail": "; ".join(parts) or f"{len(named)} named, {len(called)} called, "
                                           "the same set"}


# --- check 2: every published suite count, found rather than enumerated -------
#
# SCOPE, stated because leaving it unstated is what produced the first defect.
#
# In scope: a claim about the TOTAL number of runnable test suites, in English
# or Persian, with the number written as digits (ASCII, Persian-Indic or
# Arabic-Indic) or as an English number-word, in either order:
#     "30 test suites"            "Thirty runnable test suites"
#     "test suites is 30"         "suites: 30"
#     "با ۳۰ مجموعه‌ی آزمون"       "مجموعه‌های آزمون ۳۰ است"
#
# Out of scope, deliberately:
#   - a subset ("run 2 selected test suites", "3 failing suites") — a number
#     next to a suite-word is not always a claim about the total;
#   - any other published number: organ counts, endpoint counts, skill counts.
#     Those drift the same way and nothing here tests them.
#   - a number and a suite-word more than ~24 characters apart, or in separate
#     sentences. A claim written that loosely will be missed.
#
# A line opts out only in writing, with claimcheck:historical. Silence is not
# an exemption, and finding zero claims is a failure rather than a clean bill.

# The old version listed three phrasings and matched none of the three stale
# sites: "25 test suites" in README.md:11, "25 suites" in README.md:142 and
# "۲۴ مجموعه‌ی آزمون" in PROFILE.md:16, the last written in Persian-Indic
# digits. A checker that enumerates phrasings can only find the drift its
# author already thought of. This one scans for any number next to a
# suite-word, in either language, so a new phrasing fails by default.

SUITE_FILES = ("README.md", "PROFILE.md", ".claude-plugin/plugin.json",
               ".claude-plugin/marketplace.json")
SUITE_GLOBS = ("skills/*/SKILL.md", "docs/*.md")

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60}
_ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9}
# Generated rather than typed out: the hand-written list stopped at
# thirty-five, so "Thirty-six runnable test suites" was not a claim as far as
# the tool was concerned. A list that has to be extended by hand is a list that
# will be wrong again.
NUMBER_WORDS = {t: tv for t, tv in _TENS.items()}
NUMBER_WORDS.update({f"{t}-{o}": tv + ov
                     for t, tv in _TENS.items() for o, ov in _ONES.items()})
NUMBER_WORDS.update({"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
                     "fourteen": 14, "fifteen": 15, "sixteen": 16,
                     "seventeen": 17, "eighteen": 18, "nineteen": 19})

# A number next to a suite-word is not always a claim about the total.
# "Run 2 selected test suites while iterating" is an instruction about a
# subset, and counting it as a total was a false positive. These words, between
# the number and the suite-word, mark a subset rather than the whole.
SUBSET = (r"selected|failing|passing|remaining|extra|additional|new|other|"
          r"more|fewer|these|those|such|sample|example|of|from|out")

# A number, then at most four words, then a suite-word. English and Persian.
# \u06f0-\u06f9 and \u0660-\u0669 are the Persian and Arabic-Indic digits.
# Alternatives longest-first, and each hyphenated form also allowed with a
# space, so "Twenty one" is captured whole rather than "Twenty" alone.
_WORDS = sorted({w for k in NUMBER_WORDS for w in (k, k.replace("-", " "))},
                key=len, reverse=True)
_EN_NUM = r"(?P<n>\d+|" + "|".join(_WORDS) + r")"
# Form 1: the number comes first — "29 test suites", "Thirty-six runnable test
# suites". A subset word between the two disqualifies it.
# The subset check must cover EVERY word between the number and the suite-word,
# not just the first: "2 locally selected test suites" slipped through because
# only "locally" was tested. A negative lookahead per word position does that.
_GAP = r"(?:(?!(?:" + SUBSET + r")\b)\w+[\s-]+){0,3}?"
SUITE_EN = re.compile(
    _EN_NUM + r"\s+" + _GAP + r"(?:runnable\s+)?(?:test\s+)?suites?\b", re.I)
# Form 2: the number comes last — "The total number of test suites is 29".
# Codex found that this, the plainest way to state a total, matched nothing.
# `=` and `:` are not word characters, so a \b in front of them never matches
# after a space: "Test suites = 29" found nothing. The symbols and the words
# are now separate alternatives, each with the boundary it actually needs.
SUITE_EN_AFTER = re.compile(
    r"(?:runnable\s+)?(?:test\s+)?suites?\b[^.\n]{0,24}?"
    r"(?:[=:]|\b(?:is|are|totals?|stands?\s+at|comes?\s+to)\b)\s*"
    + _EN_NUM, re.I)
_FA_NUM = r"(?P<n>[\d\u06f0-\u06f9\u0660-\u0669]+)"
SUITE_FA = re.compile(_FA_NUM + r"\s+(?:\S+\s+){0,2}?مجموعه(?:\u200c?\u06cc)?\s+آزمون")
# Persian states a total the other way round too: "شمار مجموعه‌های آزمون ۲۹ است".
SUITE_FA_AFTER = re.compile(
    r"مجموعه(?:\u200c?(?:ی|های))?\s+آزمون[^.\n]{0,20}?" + _FA_NUM)

# A line may opt out, but only in writing. Silence is never an exemption.
EXEMPT = "claimcheck:historical"


def _value(tok: str) -> int | None:
    t = tok.strip().translate(FA_DIGITS)
    if t.isdigit():
        return int(t)
    # "Twenty one" is 21. Reading it as 20 was worse than missing it: a wrong
    # number reported confidently is the one failure this tool must not have.
    return NUMBER_WORDS.get(" ".join(tok.split()).lower().replace(" ", "-"))


def suite_claims() -> list[tuple[str, int, str, int]]:
    """Every (file, line number, text, number) that claims a suite count."""
    import glob
    paths = list(SUITE_FILES)
    for g in SUITE_GLOBS:
        paths += [os.path.relpath(x, ROOT) for x in sorted(glob.glob(os.path.join(ROOT, g)))]
    found = []
    for rel in paths:
        full = os.path.join(ROOT, rel)
        if not os.path.exists(full):
            continue
        with open(full, encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                if EXEMPT in line:
                    continue
                for rx in (SUITE_EN, SUITE_EN_AFTER, SUITE_FA, SUITE_FA_AFTER):
                    for m in rx.finditer(line):
                        v = _value(m.group("n"))
                        if v is None:
                            continue
                        row = (rel, i, m.group(0).strip(), v)
                        # two forms can match the same words; keep one per
                        # (file, line, value) so a line is not reported twice
                        if not any(r[0] == rel and r[1] == i and r[3] == v
                                   for r in found):
                            found.append(row)
    return found


def check_counts() -> dict:
    runner = read("tools/run_all_tests.sh")
    real = len(re.findall(r"^run\s+\"", runner, re.M))
    claims = suite_claims()
    bad = [f"{rel}:{ln} says {val} ({txt!r})"
           for rel, ln, txt, val in claims if val != real]
    name = f"published suite count vs the {real} in run_all_tests.sh"
    if not claims:
        return {"name": name, "ok": False,
                "detail": "found no suite-count claim anywhere, which means the "
                          "scan is broken rather than that the repo is clean"}
    return {"name": f"{name} ({len(claims)} claims found)",
            "ok": not bad,
            "detail": "every claim matches" if not bad else "; ".join(bad)}


# --- check 3: organ count claimed in prose vs what the tool reports -----------
def check_organs() -> dict:
    rc, out = run(["tools/zalos/zalcore.py", "--status"], timeout=120)
    m = re.search(r"(\d+)\s*/\s*(\d+)\s+organs active", out)
    if not m:
        # A SKIP is an unmet precondition, which the tool says with 77. A tool
        # that crashed has said nothing of the kind. This was a SKIP for every
        # rc, and zalcore --status died with PermissionError on any machine
        # without root, so the organ count went unchecked on every laptop.
        if rc == 77:
            return {"name": "organ count: README vs zalcore.py",
                    "skipped": "zalcore.py --status reported SKIP (77)"}
        last = (out.strip().splitlines() or ["no output"])[-1][:120]
        return {"name": "organ count: README vs zalcore.py", "ok": False,
                "detail": f"zalcore.py --status printed no organ total "
                          f"(rc={rc}): {last}"}
    real = f"{m.group(1)}/{m.group(2)}"
    bad = [f"README.md says {c}" for c in
           re.findall(r"organs that exist\s*—\s*(\d+/\d+)\s*verified", read("README.md"))
           if c != real]
    return {"name": f"organ count: README vs zalcore.py ({real})",
            "ok": not bad, "detail": "matches" if not bad else "; ".join(bad)}


# --- check 4: every N/M a skill publishes must come back out of the tool ---
#
# This check used to be close to vacuous. It read:
#
#     counts = re.findall(r"(\d+/\d+)[^.\n]{0,40}verified", body)
#     if counts and not re.search(r"tools/[\w/]+\.(py|sh)", body):
#         offenders.append(...)
#
# It failed only for a skill that claimed a count and named NO tool anywhere in
# the file. Every count-claiming skill names a tool, so it passed by
# construction, while its name — "no verified count without a tool that
# produces it" — promised that the count had been traced to a producer. Four of
# the findings that an outside audit later raised sat inside the space the name
# implied was covered. The check now runs the tool and compares.
#
# Not every claim can be closed here, and the ones that cannot are reported as
# such rather than silently passed: a tool that needs the network or root is
# SKIPPED BY NAME, so the output says how much it did not check.
NEEDS_NETWORK = ("libcheck.py", "srcsearch.py")
NEEDS_ROOT = ("liveiso/verify.py",)
SELFTEST_TIMEOUT = 120


def _selftest_numbers(relpath: str):
    """Run `<tool> --selftest` and return every N/M and every bare integer it
    prints, or None if it could not be run. Never a remembered value."""
    full = os.path.join(ROOT, "tools", relpath)
    if not os.path.exists(full):
        return None
    try:
        r = subprocess.run([sys.executable, "-I", full, "--selftest"],
                           cwd=ROOT, capture_output=True, text=True,
                           timeout=SELFTEST_TIMEOUT)
    except Exception:
        return None
    out = (r.stdout or "") + (r.stderr or "")
    pairs = {f"{x}/{y}" for x, y in re.findall(r"\b(\d+)\s*/\s*(\d+)\b", out)}
    ints = {int(n) for n in re.findall(r"\b(\d+)\b", out)}
    return pairs, ints, out


def _resolve_tool(name, tools_named):
    """`deskmarker.py` written without its directory: find it under tools/."""
    hit = next((t for t in tools_named if t == name or t.endswith("/" + name)), None)
    if hit:
        return hit
    if os.path.exists(os.path.join(ROOT, "tools", name)):
        return name
    matches = [os.path.relpath(os.path.join(dp, f), os.path.join(ROOT, "tools"))
               for dp, _, fs in os.walk(os.path.join(ROOT, "tools"))
               for f in fs if f == os.path.basename(name)]
    return matches[0] if len(matches) == 1 else name


def check_unsourced() -> dict:
    offenders, skipped, closed = [], [], 0
    for d in sorted(os.listdir(os.path.join(ROOT, "skills"))):
        rel = f"skills/{d}/SKILL.md"
        if not os.path.exists(os.path.join(ROOT, rel)):
            continue
        body = read(rel)
        if EXEMPT in body:
            continue
        # Each claim is tied to ITS tool -- the one named nearest before it
        # in the same paragraph, or, for `tool.py` (N/M), the tool in the
        # claim itself -- and only that tool is run. Until 2026-12-07 two
        # shortcuts hid three stale numbers (an agent audit found them):
        #   * every claim in a skill that merely NAMED a root-only tool was
        #     skipped; skill-forge mentions verify.py as history, so its
        #     "7/7 rules verified" was never checked (skillcheck prints 9/9);
        #   * only "N/M ... verified" was read, and zal-os writes
        #     `deskmarker.py` (12/12) -- the tool prints 26/26.
        # Widening the first naively then compared the live-ISO skill's boot
        # results (5/5, 7/7 ... from verify.py, which needs root and qemu)
        # with torwallcheck's output and called them wrong: a claim must be
        # judged against the tool that makes it, or skipped, never against a
        # neighbour.
        tool_rx = re.compile(r"tools/([\w/]+\.(?:py|sh))")
        tools_named = tool_rx.findall(body)
        found = [(m.group(1), m.start(1), None) for m in
                 re.finditer(r"\b(\d+\s*/\s*\d+)\b[^.\n]{0,40}verified", body)]
        for m in re.finditer(r"`(?:tools/)?([\w/.-]+\.(?:py|sh))`\s*\((\d+\s*/\s*\d+)\)", body):
            found.append((m.group(2), m.start(2), _resolve_tool(m.group(1), tools_named)))
        if not found:
            continue
        if not tools_named:
            offenders.append(f"{d} claims {found[0][0]} and names no tool")
            continue

        def cannot_run(t):
            return t.endswith(".sh") or any(t.endswith(n) for n in NEEDS_NETWORK + NEEDS_ROOT)

        for claim, pos, own in sorted(set(found), key=lambda x: x[1]):
            if own is None:
                # Every tool named earlier in the same paragraph: the claim
                # is true if any of them prints it. Not the nearest one alone
                # (agent-company names teamgen, then orchestra, then gives
                # teamgen's 11/11), and never a tool from another paragraph.
                para = body.rfind("\n\n", 0, pos)
                candidates = list(dict.fromkeys(
                    tool_rx.findall(body, para + 2 if para >= 0 else 0, pos)))
                if not candidates:
                    skipped.append(f"{d} ({claim}: names no tool in its own paragraph)")
                    continue
            else:
                candidates = [own]
            runnable = [t for t in candidates if not cannot_run(t)]
            if not runnable:
                skipped.append(f"{d} ({claim}: from {candidates[-1]}, needs network, root or Linux)")
                continue
            want = claim.replace(" ", "")
            got_any, ran_any = False, False
            for t in runnable:
                res = _selftest_numbers(t)
                if res is None:
                    continue
                ran_any = True
                if want in res[0]:
                    got_any = True
                    break
            if not ran_any:
                skipped.append(f"{d} ({claim}: {', '.join(runnable)} would not run)")
            elif got_any:
                closed += 1
            elif len(runnable) < len(candidates):
                skipped.append(f"{d} ({claim}: not printed by {', '.join(runnable)}; it may come "
                               f"from {', '.join(c for c in candidates if cannot_run(c))}, "
                               "which needs network, root or Linux)")
            else:
                offenders.append(f"{d} publishes {claim}, which "
                                 f"{', '.join(runnable)} did not print")
    detail = f"{closed} claim(s) traced to a tool that printed them"
    if skipped:
        detail += f"; not closed here: {'; '.join(skipped)}"
    if offenders:
        detail = "; ".join(offenders) + " | " + detail
    return {"name": "every published N/M re-derived by running the tool",
            "ok": not offenders, "detail": detail}


# --- check 5: a security claim is only allowed while it is true ---------------
def check_security_claims() -> dict:
    """Words like "fail closed" are allowed only where the control exists.

    The Tor unit in the live-image build described itself as "Force all
    traffic through Tor, fail closed", and a full-project audit found that
    there are no ip6tables rules anywhere in this repository and that
    TOR_UID falls back to 0 -- root -- whose traffic the next rule ACCEPTs
    straight to the clear net. So it filtered IPv4 for non-root users, and
    said something much stronger.

    The claim was withdrawn rather than the firewall changed, because a
    security control is the owner's decision and a false label is worse than
    no label. This check is what stops the words coming back on their own:
    they are permitted again the moment the thing they describe is real, and
    not before. A banned string would have to be un-banned by hand, which is
    how a guard becomes a lie in the other direction.
    """
    build = read("tools/liveiso/build_debian_live.sh")
    # The script that goes INTO the image, and nothing else. This used to
    # search every .sh and .py under tools/, and once torwallcheck.py and
    # mutate.py named ip6tables and disable_ipv6 -- as a test and as a
    # mutation -- the check passed with both controls deleted from the build:
    # its evidence was the test that looks for the rule, not the rule.
    wall = re.search(r"miras-torwall\" <<'F'\n(.*?)\nF\n", build, re.S)
    wall = wall.group(1) if wall else ""
    have_v6 = "ip6tables -P OUTPUT DROP" in wall or "disable_ipv6" in wall
    have_uid = 'echo 0' not in build.split("TOR_UID=")[1].splitlines()[0] \
        if "TOR_UID=" in build else True

    strong = []
    for pat, needs, why in (
        (r"fail[- ]closed", have_v6 and have_uid,
         "no ip6tables rule exists and TOR_UID falls back to root"),
        (r"Force all traffic", have_v6,
         "IPv6 is outside every rule in this repository"),
        (r"never leak out", have_v6,
         "LAN traffic is ACCEPTed directly and IPv6 is unfiltered"),
    ):
        for m in re.finditer(pat, build, re.I):
            if not needs:
                ln = build[:m.start()].count("\n") + 1
                strong.append(f"build_debian_live.sh:{ln} says "
                              f"{m.group(0)!r} but {why}")
    return {"name": "privacy claims vs the rules that exist",
            "ok": not strong,
            "detail": ("every claim in the privacy profile is backed by a rule"
                       if not strong else "; ".join(strong))}


CHECKS = {"endpoints": check_endpoints, "counts": check_counts,
          "organs": check_organs, "unsourced": check_unsourced,
          "security": check_security_claims}


def selftest() -> int:
    """compare_sets is the whole idea, so it is what the self-test attacks."""
    cases = [
        ("identical sets pass", ({"a", "b"}, {"a", "b"}), True),
        ("a claimed member that fails is caught", ({"a", "b"}, {"a"}), False),
        ("an undocumented pass is caught", ({"a"}, {"a", "b"}), False),
        ("SAME SIZE, swapped members is caught", ({"a", "b"}, {"a", "c"}), False),
        ("empty against empty passes", (set(), set()), True),
        ("claimed with nothing passing is caught", ({"a"}, set()), False),
    ]
    fails = []
    for name, (c, a), want in cases:
        got, detail = compare_sets(c, a)
        bad = got != want
        print(("  FAIL  " if bad else "  PASS  ") + name + (f"   -> {detail}" if bad else ""))
        if bad:
            fails.append(name)
    got, detail = compare_sets({"a", "b"}, {"a", "c"})
    if "identical" not in detail:
        print("  FAIL  the same-size case explains why it hid"); fails.append("explains")
    else:
        print("  PASS  the same-size case explains why it hid")
    print()
    if fails:
        print(f"{len(fails)} failed"); return 1
    print("all claimcheck self-tests passed")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", choices=sorted(CHECKS))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()

    todo = [a.only] if a.only else list(CHECKS)
    results = [CHECKS[k]() for k in todo]
    if a.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            if "skipped" in r:
                print(f"  SKIP  {r['name']}\n          {r['skipped']}")
            else:
                print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['name']}\n          {r['detail']}")
    failed = [r for r in results if not r.get("ok", True) and "skipped" not in r]
    skipped = [r for r in results if "skipped" in r]
    print(f"\n{len(results) - len(failed) - len(skipped)} passed, {len(failed)} failed, "
          f"{len(skipped)} skipped of {len(results)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
