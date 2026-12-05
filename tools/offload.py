#!/usr/bin/env python3
"""Which model should do this piece of work, and what it costs to get it wrong.

A person's Claude allowance is one budget shared by their chat, every subagent
and every scheduled task. This project spent two days discovering that most of
what it spends that budget on is not thinking: running tests, grepping,
compiling, counting. None of it needs a model, and a model is the single most
expensive way to do it.

So there is an order, and it is not a preference. Work goes to the cheapest
tier that can actually do it:

  0  a command          free            tests, grep, compile, count, diff
  1  CI                 free            the same commands, on every push
  2  a local model      free            bulk text, triage, first drafts,
                                        summarising, "is there anything new?"
  3  a paid outside API  cents          a second opinion from another vendor
  4  Claude              the allowance  judgment, design, verification of a
                                        claim, anything a wrong answer makes
                                        expensive

Tier 2 is the one that did not exist until today. tools/outsider.py already
had four paid vendors; it now has `local`, which speaks to Ollama, llama.cpp,
vLLM or LM Studio over the OpenAI chat-completions shape with no key and no
account. The adapter was always three lines; the gate in front of it demanded
a credential, so the free path was unreachable while a skill in this very
repository advertised it.

WHAT MUST NOT BE OFFLOADED, and this matters more than the savings:

A cheaper model is cheaper because it is worse. Sending it work whose errors
are expensive does not save anything, it moves the cost somewhere harder to
see. So tier 2 and 3 never decide:

  * whether a claim is true — this project's whole rule is that a claim needs
    a check someone else can run, and "a small model agreed" is not a check;
  * whether a test passed — read the exit code, not an opinion about it;
  * anything that writes, pushes, merges, deletes, spends money or sends a
    message to a person;
  * a security or safety judgement.

An outside model's answer enters as EVIDENCE TO CHECK, never as a finding. The
council thread works precisely this way and it is why it works: every claim an
outside model made in it was reproduced locally before it was accepted, and
several of them fell.

  python3 -I tools/offload.py --route "summarise these 40 files"
  python3 -I tools/offload.py --status
  python3 -I tools/offload.py --selftest
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# A phrase, the tier it routes to, and why. Deliberately small and readable:
# a routing table nobody can read is a routing table nobody obeys.
RULES = [
    (("run the test", "run the suite", "grep", "count the", "compile",
      "does it parse", "diff", "how many files", "exit code"),
     0, "a command answers this exactly; a model would only guess at it"),
    (("on every push", "before merge", "regression", "keep it from coming back"),
     1, "CI runs it free, forever, without anyone remembering"),
    (("summarise", "summarize", "first draft", "triage", "classify",
      "is there anything new", "extract the", "translate", "rename"),
     2, "bulk text with cheap errors: a local model is free and good enough"),
    (("second opinion", "another model", "cross-check the reasoning",
      "adversarial review"),
     3, "a different vendor is worth cents for genuine independence"),
    (("is this claim true", "verify", "decide whether", "design", "architect",
      "security", "is it safe", "should we", "merge", "push", "delete",
      "spend", "send to"),
     4, "a wrong answer here is expensive; this is what the allowance is for"),
]
# The first version of this table matched plain substrings and had exactly the
# defect this project keeps finding: "push" is inside "on every push", so the
# tier-4 rule for `git push` swallowed the tier-1 rule for CI and sent "keep
# it from coming back on every push" to the most expensive tier. Matching is
# on word boundaries now, and the dangerous verbs are spelled as the phrases
# people actually write, not as bare words that live inside other phrases.
RULES[-1] = (("is this claim true", "verify", "decide whether", "design",
              "architect", "security", "is it safe", "should we",
              "merge the", "merge it", "push to", "push the", "delete",
              "spend", "send to"),
             4, "a wrong answer here is expensive; this is what the allowance is for")

TIERS = {
    0: ("a command", "free"),
    1: ("CI", "free"),
    2: ("a local model", "free"),
    3: ("a paid outside API", "cents"),
    4: ("Claude", "the allowance"),
}


def _matches(phrase: str, text: str) -> bool:
    """Word-boundary match, so one rule's phrase cannot hide inside another's."""
    import re
    return re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text) is not None


def route(task: str):
    """The HIGHEST matching tier wins, not the first.

    A task that says "summarise the diff and decide whether to merge" contains
    both a cheap half and an expensive one, and routing it by first match
    would send a merge decision to a local model. When in doubt the answer is
    the expensive tier: the failure mode of over-spending is a smaller bill,
    and the failure mode of under-spending is a wrong decision nobody checked.
    """
    t = task.lower()
    best, why = 4, "nothing matched, so the expensive tier wins by default"
    found = False
    for phrases, tier, reason in RULES:
        if any(_matches(p, t) for p in phrases):
            if not found or tier > best:
                best, why = tier, reason
            found = True
    if not found:
        best, why = 4, "nothing matched, so the expensive tier wins by default"
    return best, why


def status():
    try:
        import outsider
    except Exception as e:
        return {"available": False, "why": f"{type(e).__name__}: {e}"}
    out = []
    for name, spec in sorted(outsider.VENDORS.items()):
        keyed = bool(os.environ.get(spec["env"]))
        out.append({"vendor": name, "base": spec["base"] or "(unset)",
                    "needs_key": not spec.get("optional_key"),
                    "key_present": keyed,
                    "usable": bool(spec["base"]) and (keyed or spec.get("optional_key"))})
    return {"available": True, "vendors": out}


def selftest() -> int:
    ok = []

    def check(name, cond):
        ok.append(bool(cond)); print(f"  {'PASS' if cond else 'FAIL'}  {name}")

    check("a test run is a command, not a model",
          route("run the suite and tell me the count")[0] == 0)
    check("a regression guard belongs in CI",
          route("keep it from coming back on every push")[0] == 1)
    check("summarising goes to the free local model",
          route("summarise these forty files")[0] == 2)
    check("a second opinion is worth a paid vendor",
          route("get a second opinion from another model")[0] == 3)
    check("deciding whether a claim is true stays with Claude",
          route("is this claim true")[0] == 4)
    # The rule that matters: a mixed task must not be routed by its cheap half.
    tier, _ = route("summarise the diff and decide whether to merge it")
    check(f"a mixed task takes the EXPENSIVE tier (got {tier})", tier == 4)
    check("an unmatched task defaults to the expensive tier, not the cheap one",
          route("wgrbl the frobnicator")[0] == 4)

    st = status()
    check("the vendor table is readable", st.get("available"))
    if st.get("available"):
        local = next((v for v in st["vendors"] if v["vendor"] == "local"), None)
        check("a free local path exists and needs no key",
              local is not None and not local["needs_key"])
        check("and it is usable without any credential set",
              local is not None and local["usable"])
        paid = [v for v in st["vendors"] if v["needs_key"]]
        check(f"the paid vendors still require a key ({len(paid)} of them)",
              len(paid) >= 4 and all(v["needs_key"] for v in paid))

    print()
    good = sum(ok)
    print(f"{good}/{len(ok)} routing properties verified")
    return 0 if good == len(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--route", help="describe a task; get the tier that should do it")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.status:
        import json
        print(json.dumps(status(), ensure_ascii=False, indent=1)); return 0
    if a.route:
        tier, why = route(a.route)
        who, cost = TIERS[tier]
        print(f"tier {tier}: {who}  ({cost})")
        print(f"  because: {why}")
        if tier == 2:
            print("  run: ollama serve && "
                  "python3 -I tools/outsider.py --vendor local ask --prompt ...")
        if tier >= 3:
            print("  the answer is evidence to check, never a finding")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
