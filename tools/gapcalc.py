"""Feasibility gap calculator — turns an ambition into a number and a verdict.

Each requirement gets the value the goal needs and the best value achieved today.
The ratio decides the verdict, the worst axis is the binding constraint, and
improving anything else first is motion without progress.

  python3 gapcalc.py spec.json   |   --selftest
"""
import argparse, json, math, sys
def classify(ratio):
    if ratio <= 1: return "already met", "no work needed on this axis"
    if ratio < 3: return "engineering", "reachable with effort and money"
    if ratio < 100: return "generational", "needs a step change or a different mechanism"
    return "wrong approach", "this route almost certainly cannot close it"
def years_at_trend(ratio, annual_improvement):
    if ratio <= 1: return 0.0
    if not annual_improvement or annual_improvement <= 0: return None
    return math.log(ratio) / math.log(1 + annual_improvement)
def analyse(reqs, law_blocked=None):
    rows = []
    for r in reqs:
        need, have = float(r["need"]), float(r["have"])
        ratio = need / have if r.get("higher_is_better", True) else have / need
        kind, note = classify(ratio)
        rows.append({"axis": r["axis"], "need": need, "have": have, "unit": r.get("unit", ""),
                     "ratio": round(ratio, 3), "class": kind, "note": note,
                     "years_at_trend": (lambda y: round(y, 1) if y is not None else None)(
                         years_at_trend(ratio, r.get("annual_improvement")))})
    binding = max(rows, key=lambda x: x["ratio"]) if rows else None
    if law_blocked:
        verdict, why = "incompatible with known law", law_blocked
    elif any(r["class"] == "wrong approach" for r in rows):
        verdict, why = "blocked pending discovery", f"{binding['axis']} is off by {binding['ratio']}x"
    elif any(r["class"] == "generational" for r in rows):
        verdict, why = "blocked pending discovery", f"{binding['axis']} needs a step change"
    else:
        verdict, why = "achievable", "every axis is within engineering reach"
    return {"axes": rows, "binding_constraint": binding["axis"] if binding else None,
            "verdict": verdict, "why": why}
def report(a):
    w = max(len(r["axis"]) for r in a["axes"])
    print(f"{'AXIS'.ljust(w)} | {'NEED':>12} | {'HAVE':>12} | {'RATIO':>8} | CLASS")
    print("-" * (w + 52))
    for r in a["axes"]:
        print(f"{r['axis'].ljust(w)} | {r['need']:>12.4g} | {r['have']:>12.4g} | {r['ratio']:>8.3g} | {r['class']}"
              + (f"  ({r['years_at_trend']}y at trend)" if r["years_at_trend"] else ""))
    print(f"\nBINDING CONSTRAINT : {a['binding_constraint']}")
    print(f"VERDICT            : {a['verdict']} — {a['why']}")
def selftest():
    r = []
    def t(n, c): r.append((n, bool(c)))
    easy = analyse([{"axis": "cost", "need": 100, "have": 50},
                    {"axis": "weight", "need": 10, "have": 8}])
    t("small ratios give an achievable verdict", easy["verdict"] == "achievable")
    hard = analyse([{"axis": "energy density", "need": 40, "have": 1, "unit": "MJ/kg"},
                    {"axis": "cost", "need": 100, "have": 80}])
    t("a 40x gap is not called achievable", hard["verdict"] == "blocked pending discovery")
    t("the worst axis is named as the binding constraint", hard["binding_constraint"] == "energy density")
    t("a 3-100x gap is generational",
      classify(40)[0] == "generational" and classify(2)[0] == "engineering")
    t("beyond 100x the approach itself is wrong", classify(500)[0] == "wrong approach")
    law = analyse([{"axis": "speed", "need": 4e8, "have": 3e8}], law_blocked="exceeds the speed of light")
    t("a law-blocked goal overrides every ratio", law["verdict"] == "incompatible with known law")
    y = years_at_trend(1000, 0.4)
    t("trend extrapolation is reported in years", 20 < y < 22)
    t("no trend given means no fabricated timeline", years_at_trend(10, None) is None)
    met = analyse([{"axis": "range", "need": 100, "have": 200}])
    t("an axis already met is not counted as a gap", met["axes"][0]["class"] == "already met")
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    good = sum(1 for _, ok in r if ok)
    print(f"\n{good}/{len(r)} feasibility rules verified")
    return good == len(r)
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("spec", nargs="?")
    ap.add_argument("--selftest", action="store_true"); a = ap.parse_args()
    if a.selftest or not a.spec: sys.exit(0 if selftest() else 1)
    s = json.load(open(a.spec, encoding="utf-8"))
    report(analyse(s["requirements"], s.get("law_blocked")))
