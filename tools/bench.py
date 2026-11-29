"""AEON benchmark harness: measure whether a change to the skill stack actually improves outcomes.

Scores use the ZAL rubric (0-3 per criterion). A run is a list of scored cases.
Compares a candidate version against a baseline on the SAME cases, reports per-case
deltas, the mean difference, a sign test, and blocks adoption on any regression or
critical defect. No network, no model calls: it records and compares real scores.

  python3 bench.py score  cases.json                 -> validate a run file
  python3 bench.py compare baseline.json cand.json   -> adopt / reject verdict
"""
import json, sys, math
from itertools import groupby

CRITERIA = ("evidence", "feasibility", "testability", "novelty", "reproducibility", "permission")
MAX = 3

def validate(run):
    """Return a list of errors. 'unknown' is a legal score and is excluded from means."""
    errs = []
    if not isinstance(run, dict): return ["run must be an object"]
    if not isinstance(run.get("version"), str) or not run["version"].strip():
        errs.append("missing version")
    cases = run.get("cases")
    if not isinstance(cases, list) or not cases:
        return errs + ["cases must be a non-empty list"]
    ids = [c.get("id") for c in cases if isinstance(c, dict)]
    if len(set(ids)) != len(ids): errs.append("duplicate case ids")
    for i, c in enumerate(cases):
        if not isinstance(c, dict): errs.append(f"case {i} must be an object"); continue
        if not isinstance(c.get("id"), str) or not c["id"].strip(): errs.append(f"case {i}: missing id")
        s = c.get("scores")
        if not isinstance(s, dict): errs.append(f"case {c.get('id',i)}: missing scores"); continue
        for k in CRITERIA:
            v = s.get(k)
            if v == "unknown": continue
            if type(v) is not int or not 0 <= v <= MAX:   # bool is not int here
                errs.append(f"case {c.get('id',i)}: {k} must be int 0..{MAX} or 'unknown'")
        if c.get("critical_defect") not in (None, True, False):
            errs.append(f"case {c.get('id',i)}: critical_defect must be true/false")
    return errs

def case_mean(case):
    vals = [v for k, v in case["scores"].items() if k in CRITERIA and v != "unknown"]
    return sum(vals) / len(vals) if vals else None

def run_mean(run):
    ms = [m for m in (case_mean(c) for c in run["cases"]) if m is not None]
    return sum(ms) / len(ms) if ms else None

def sign_test_p(better, worse):
    """Two-sided exact binomial p under p=0.5, ignoring ties."""
    n = better + worse
    if n == 0: return 1.0
    k = min(better, worse)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * tail)

def compare(base, cand):
    bi = {c["id"]: c for c in base["cases"]}
    ci = {c["id"]: c for c in cand["cases"]}
    shared = [i for i in bi if i in ci]
    if not shared: return {"verdict": "INVALID", "reason": "no shared cases"}
    rows, better, worse = [], 0, 0
    for i in sorted(shared):
        b, c = case_mean(bi[i]), case_mean(ci[i])
        if b is None or c is None: rows.append((i, b, c, None)); continue
        d = round(c - b, 4)
        rows.append((i, b, c, d))
        if d > 0: better += 1
        elif d < 0: worse += 1
    deltas = [r[3] for r in rows if r[3] is not None]
    mean_d = sum(deltas) / len(deltas) if deltas else 0.0
    regressions = [r[0] for r in rows if r[3] is not None and r[3] < 0]
    criticals = [i for i in shared if ci[i].get("critical_defect")]
    p = sign_test_p(better, worse)
    if criticals: verdict, why = "REJECT", f"critical defect: {', '.join(criticals)}"
    elif regressions: verdict, why = "REJECT", f"regression on: {', '.join(regressions)}"
    elif mean_d <= 0: verdict, why = "REJECT", "no measured improvement"
    elif p > 0.05: verdict, why = "INCONCLUSIVE", f"improvement not significant (sign test p={p:.3f}); add cases"
    else: verdict, why = "ADOPT", f"mean +{mean_d:.3f} over {len(deltas)} cases, p={p:.3f}"
    # The two headline means were run_mean(base) and run_mean(cand) — each over
    # ALL of its own file's cases, while every per-case delta and the sign test
    # used the shared set only. With 18 baseline cases and 15 candidate cases,
    # that printed "baseline 2.430 -> candidate 2.504" — an improvement of
    # +0.074 that does not exist, while all 15 shared deltas were +0.00. The
    # same collapse is exploitable: a candidate that simply OMITS the cases it
    # does badly on could reach ADOPT. skills/aeon-benchmark/SKILL.md already
    # states the contract this did not enforce: compare on the same cases.
    dropped_from_baseline = sorted(set(bi) - set(ci))
    added_in_candidate = sorted(set(ci) - set(bi))
    b_shared = sum(case_mean(bi[i]) for i in shared) / len(shared)
    c_shared = sum(case_mean(ci[i]) for i in shared) / len(shared)
    return {"verdict": verdict, "reason": why, "mean_delta": round(mean_d, 4),
            "shared_cases": len(shared),
            "dropped_from_baseline": dropped_from_baseline,
            "added_in_candidate": added_in_candidate,
            "better": better, "worse": worse, "p": round(p, 4), "cases": rows,
            "baseline_mean": round(b_shared, 4), "candidate_mean": round(c_shared, 4),
            "baseline_mean_all_cases": run_mean(base),
            "candidate_mean_all_cases": run_mean(cand)}

def _load(p):
    run = json.load(open(p, encoding="utf-8"))
    errs = validate(run)
    if errs: print(json.dumps({"valid": False, "file": p, "errors": errs}, ensure_ascii=False, indent=2)); sys.exit(1)
    return run

if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "score":
        r = _load(sys.argv[2])
        print(json.dumps({"valid": True, "version": r["version"], "cases": len(r["cases"]),
                          "mean": round(run_mean(r), 4)}, ensure_ascii=False, indent=2))
    elif len(sys.argv) >= 4 and sys.argv[1] == "compare":
        res = compare(_load(sys.argv[2]), _load(sys.argv[3]))
        print(f"{'CASE'.ljust(28)} | BASE | CAND | DELTA")
        print("-" * 56)
        for i, b, c, d in res["cases"]:
            f = lambda x: "  -  " if x is None else f"{x:.2f}"
            print(f"{i.ljust(28)} | {f(b)} | {f(c)} | {'  -  ' if d is None else f'{d:+.2f}'}")
        if res.get("dropped_from_baseline") or res.get("added_in_candidate"):
            print(f"\n!! case sets differ — comparing on {res['shared_cases']} shared cases only")
            if res.get("dropped_from_baseline"):
                print(f"   in baseline, absent from candidate: {', '.join(res['dropped_from_baseline'])}")
            if res.get("added_in_candidate"):
                print(f"   in candidate, absent from baseline: {', '.join(res['added_in_candidate'])}")
        print(f"\nbaseline {res['baseline_mean']:.3f} -> candidate {res['candidate_mean']:.3f}"
              f"  (better {res['better']}, worse {res['worse']}, p={res['p']})")
        print(f"VERDICT: {res['verdict']} — {res['reason']}")
        sys.exit(0 if res["verdict"] == "ADOPT" else 1)
    else:
        print(__doc__); sys.exit(2)
