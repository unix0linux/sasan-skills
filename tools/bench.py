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

# One rubric point on one of the criteria, as a change in a case mean. This is
# the smallest effect a single scorer keystroke can produce, and it is the floor
# an improvement has to clear to be called one. Derived from CRITERIA rather
# than typed, so adding a criterion moves it.
MIN_EFFECT = 1.0 / len(CRITERIA)


def _scored(case, criterion):
    """True if this case gives this criterion a real number, not "unknown"."""
    v = case.get("scores", {}).get(criterion, "unknown")
    return isinstance(v, (int, float)) and not isinstance(v, bool)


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

    # A candidate must not be allowed to choose the population it is judged on.
    # The comment below this block has named this exploit since 2026-11-29 and
    # said the contract was not enforced — and then did not enforce it:
    # dropped_from_baseline was computed AFTER the verdict and consulted by no
    # branch. Measured: a candidate that regresses three frozen cases to zero
    # gets REJECT; delete those three cases from the file and the same
    # candidate gets "ADOPT, mean +0.067 over 15 cases, p=0.031" and exit 0.
    # The `!!` warning printed above it blocks nothing, and a scheduled task
    # that obeys the verdict adopts a version that zeroes three cases.
    dropped_from_baseline = sorted(set(bi) - set(ci))

    # Deleting a case is one way to leave the comparison; emptying it is
    # another, and the first fix closed only the first. Codex's counterexample,
    # reproduced on b298081: keep all 18 ids, set every criterion of the three
    # regressed cases to "unknown", and the verdict goes from REJECT to
    # "ADOPT, mean +0.256 over 15 cases" — the phrase "over 15 cases" printed
    # beside 18 present ids. case_mean() skips "unknown" and returns None, and
    # a None delta was simply not appended to `deltas`, so the case left the
    # population without leaving the file. On the fixed SHA the same input
    # stopped being an ADOPT and started being a TypeError in the shared-mean
    # arithmetic — a crash is not a defence, it is the same defect with a
    # traceback.
    #
    # A case the baseline scored and the candidate does not is withdrawn
    # coverage. That is a REJECT, named, and the names are the point: the whole
    # class is a population changing without anybody being told.
    # Case-level was still the wrong granularity, and Codex's decisive test
    # proved it on 90e0ecf: take six cases, set ONE criterion to 3 and the
    # other FIVE to "unknown". The case still has a mean — over the single
    # surviving criterion — so `case_mean` returns a number, the case stays in
    # the population, and dropping five sixths of the measurement reads as
    #
    #     ADOPT - mean +0.213 over 18 cases
    #
    # Withdrawing coverage was rendered as an improvement of 0.213. So the
    # comparison is on the fixed (case id, criterion) MATRIX, as the council
    # proposed: any cell the baseline scored and the candidate does not is
    # named, whether it is one cell or all six.
    withdrawn_cells = sorted(
        f"{i}.{k}" for i in shared for k in CRITERIA
        if _scored(bi[i], k) and not _scored(ci[i], k))

    # The sign test could never perform a sign test. An exhaustive enumeration
    # of 1,118,480 baseline/candidate configurations found `worse > 0` reachable
    # at the p-branch in ZERO of them: the regression gate two lines above
    # already rejects every case with a single worsened case, so by the time p
    # is read, worse is identically 0 and p == 2^(1-better) — a relabelling of
    # the count of improved cases. It carries no information about scorer
    # noise, which is the only thing a significance test was installed to
    # screen. Two proofs that it has no power: adding ONE rubric point in ONE
    # criterion on 6 of 18 cases reaches p=0.031 and ADOPT, and maxing those
    # same 6 cases to 3/3 everywhere — a mean delta 3.8x larger — returns the
    # SAME p=0.0312. Magnitude is invisible to it.
    #
    # The gate is not loosened to rescue the test; a no-regression rule is
    # stronger than a sign test and is kept. Instead the honest screen is on
    # MAGNITUDE: an improvement must be bigger than what one scorer keystroke
    # can produce. One rubric point on one of the six criteria moves a case
    # mean by 1/6, so MIN_EFFECT is that, and a run whose mean improvement is
    # smaller than a single point on a single criterion in a single case is
    # INCONCLUSIVE rather than significant.
    under_powered = worse == 0 and better > 0

    if criticals: verdict, why = "REJECT", f"critical defect: {', '.join(criticals)}"
    elif withdrawn_cells:
        shown = ", ".join(withdrawn_cells[:8])
        more = f" and {len(withdrawn_cells) - 8} more" if len(withdrawn_cells) > 8 else ""
        verdict, why = "REJECT", (
            f"the candidate withdraws {len(withdrawn_cells)} scored cell(s) the "
            f"baseline measured: {shown}{more} — reducing coverage is not an "
            f"improvement, and 'unknown' removes a cell from the comparison as "
            f"surely as deleting the case")
    elif dropped_from_baseline:
        verdict, why = "REJECT", ("the candidate omits frozen baseline case(s): "
                                  + ", ".join(dropped_from_baseline)
                                  + " — compare on the same cases or state the change")
    elif regressions: verdict, why = "REJECT", f"regression on: {', '.join(regressions)}"
    elif mean_d <= 0: verdict, why = "REJECT", "no measured improvement"
    elif mean_d < MIN_EFFECT:
        verdict, why = "INCONCLUSIVE", (
            f"mean +{mean_d:.3f} is smaller than one rubric point on one "
            f"criterion ({MIN_EFFECT:.3f}); within scorer noise")
    elif p > 0.05: verdict, why = "INCONCLUSIVE", f"only {better} of {len(deltas)} cases improved (p={p:.3f}); add cases"
    elif under_powered: verdict, why = "ADOPT", (
        f"mean +{mean_d:.3f} over {len(deltas)} cases clears the "
        f"{MIN_EFFECT:.3f} noise floor; {better} improved and 0 worsened, so "
        f"p={p:.3f} is a restatement of that count, not evidence about noise — "
        f"the magnitude is what carries this verdict")
    else: verdict, why = "ADOPT", (
        f"mean +{mean_d:.3f} over {len(deltas)} cases, {better} improved, "
        f"{worse} worsened, p={p:.3f}")
    # The two headline means were run_mean(base) and run_mean(cand) — each over
    # ALL of its own file's cases, while every per-case delta and the sign test
    # used the shared set only. With 18 baseline cases and 15 candidate cases,
    # that printed "baseline 2.430 -> candidate 2.504" — an improvement of
    # +0.074 that does not exist, while all 15 shared deltas were +0.00. The
    # same collapse is exploitable: a candidate that simply OMITS the cases it
    # does badly on could reach ADOPT. skills/aeon-benchmark/SKILL.md already
    # states the contract this did not enforce: compare on the same cases.
    added_in_candidate = sorted(set(ci) - set(bi))
    # Only cases both sides actually scored, and never a crash: the previous
    # version summed case_mean() over every shared id and raised TypeError the
    # moment one side returned None.
    both = [i for i in shared
            if case_mean(bi[i]) is not None and case_mean(ci[i]) is not None]
    b_shared = (sum(case_mean(bi[i]) for i in both) / len(both)) if both else None
    c_shared = (sum(case_mean(ci[i]) for i in both) / len(both)) if both else None
    return {"verdict": verdict, "reason": why, "mean_delta": round(mean_d, 4),
            "shared_cases": len(shared),
            "dropped_from_baseline": dropped_from_baseline,
            "added_in_candidate": added_in_candidate,
            "better": better, "worse": worse, "p": round(p, 4), "cases": rows,
            "scored_by_both": len(both),
            "withdrawn_cells": withdrawn_cells,
            "baseline_mean": round(b_shared, 4) if b_shared is not None else None,
            "candidate_mean": round(c_shared, 4) if c_shared is not None else None,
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
