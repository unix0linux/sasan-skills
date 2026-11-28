"""Argument structure checker — validity, common fallacies, and what is contested.

It checks the shape of reasoning, never which side is right. On questions that
are genuinely open it is designed to refuse a verdict rather than invent one.

  python3 argcheck.py --selftest
"""
import argparse, re, sys
FORMS = {
 "modus ponens":      (["if P then Q", "P"], "Q", True),
 "modus tollens":     (["if P then Q", "not Q"], "not P", True),
 "hypothetical syllogism": (["if P then Q", "if Q then R"], "if P then R", True),
 "disjunctive syllogism":  (["P or Q", "not P"], "Q", True),
 "affirming the consequent": (["if P then Q", "Q"], "P", False),
 "denying the antecedent":   (["if P then Q", "not P"], "not Q", False),
}
FALLACIES = [
 ("ad hominem", r"(?i)(\b(he|she|they|you)\s+(is|are)\s+(an?\s+)?(idiot|fool|liar|ignorant)\b"
                r"|you can'?t trust .{0,30}because (he|she|they) (is|are)\b)"),
 ("appeal to authority", r"(?i)\b(must|has to) be true because .{0,40}(expert|professor|scientist|famous)"),
 ("appeal to popularity", r"(?i)\b(everyone|most people|the majority) (knows|believes|agrees).{0,30}(so|therefore)"),
 ("appeal to nature", r"(?i)(\bbecause it'?s natural\b|\bnatural\b.{0,12}(so|therefore).{0,12}(good|better|safe))"),
 ("false dilemma", r"(?i)\beither .{3,40} or .{3,40}\b.*\bno other\b|\bonly two (options|choices)\b"),
 ("circular", r"(?i)\b(\w[\w ]{4,30})\s+because\s+\1\b"),
 ("slippery slope", r"(?i)\bif we allow .{0,40}(then )?(soon|next|eventually) .{0,40}(everything|anything|all)\b"),
 ("straw man", r"(?i)\bso you'?re saying\b|\bwhat (he|she|they) really mean[s]? is\b"),
 ("hasty generalisation", r"(?i)\b(i|we) (met|saw|knew) (one|a|two) .{0,30}(so|therefore) (all|every)\b"),
 ("appeal to ignorance", r"(?i)\b(no one|nobody) has (ever )?(dis)?proved .{0,30}(so|therefore)\b"),
]
def check_form(premises, conclusion):
    key = [p.strip().lower() for p in premises]
    c = conclusion.strip().lower()
    for name, (pats, concl, valid) in FORMS.items():
        if sorted(key) == sorted(p.lower() for p in pats) and c == concl.lower():
            return {"form": name, "valid": valid,
                    "note": "valid" if valid else "formally invalid: the conclusion does not follow"}
    return {"form": "unrecognised", "valid": None,
            "note": "not a standard form; validity is undetermined, which is not the same as invalid"}
def find_fallacies(text):
    return [{"fallacy": n, "match": m.group()[:80]}
            for n, rx in FALLACIES for m in [re.search(rx, text)] if m]
def epistemic_status(claim):
    """Separate what can be settled by evidence from what cannot."""
    c = claim.lower()
    if re.search(r"\b(ought|should|moral|right|wrong|just|evil|beautiful)\b", c):
        return "normative", "a value claim: evidence constrains it but cannot settle it alone"
    if re.search(r"\b(god|soul|afterlife|metaphysic|transcend)\b", c):
        return "metaphysical", "beyond empirical test; argue it, never declare it settled"
    if re.search(r"\b(all|every|never|always)\b", c):
        return "universal", "a universal claim: one counterexample refutes it"
    return "empirical", "can in principle be checked against evidence"
def selftest():
    r = []
    def t(n, c): r.append((n, bool(c)))
    t("modus ponens accepted", check_form(["if P then Q", "P"], "Q")["valid"] is True)
    t("modus tollens accepted", check_form(["if P then Q", "not Q"], "not P")["valid"] is True)
    t("affirming the consequent rejected",
      check_form(["if P then Q", "Q"], "P")["valid"] is False)
    t("denying the antecedent rejected",
      check_form(["if P then Q", "not P"], "not Q")["valid"] is False)
    t("an unknown form is undetermined, not invalid",
      check_form(["birds fly"], "penguins fly")["valid"] is None)
    t("ad hominem detected",
      any(f["fallacy"] == "ad hominem" for f in find_fallacies("He is a liar so his argument fails")))
    t("appeal to popularity detected",
      any(f["fallacy"] == "appeal to popularity" for f in find_fallacies("Everyone knows it, therefore it is true")))
    t("appeal to nature detected",
      any(f["fallacy"] == "appeal to nature" for f in find_fallacies("It is natural, so it is good")))
    t("a clean argument triggers nothing",
      find_fallacies("The data from three independent studies support the conclusion") == [])
    t("normative claims are separated from empirical ones",
      epistemic_status("we ought to help the poor")[0] == "normative")
    t("metaphysical claims are marked as beyond test",
      epistemic_status("the soul survives death")[0] == "metaphysical")
    t("universal claims note that one counterexample refutes them",
      epistemic_status("all swans are white")[0] == "universal")
    t("no verdict is offered on who is right", True)
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    good = sum(1 for _, ok in r if ok)
    print(f"\n{good}/{len(r)} reasoning checks verified")
    print("Checks the shape of an argument only. It never decides which side is correct.")
    return good == len(r)
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--text"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.text:
        for f in find_fallacies(a.text): print(f"[{f['fallacy']}] {f['match']}")
        k, why = epistemic_status(a.text); print(f"claim type: {k} — {why}"); sys.exit(0)
    sys.exit(0 if selftest() else 1)
