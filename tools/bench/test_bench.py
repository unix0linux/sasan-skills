import unittest, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bench
from bench import validate, compare, case_mean, sign_test_p

def mk(v, *scores):
    return {"version": v, "cases": [{"id": f"c{i}", "scores": dict(zip(
        ("evidence","feasibility","testability","novelty","reproducibility","permission"), s))}
        for i, s in enumerate(scores)]}
SIX = lambda n: (n,)*6

class T(unittest.TestCase):
    def test_valid(self): self.assertEqual(validate(mk("1.0", SIX(2))), [])
    def test_bool_rejected(self):
        r = mk("1.0", SIX(2)); r["cases"][0]["scores"]["evidence"] = True
        self.assertTrue(validate(r))
    def test_out_of_range(self):
        r = mk("1.0", SIX(2)); r["cases"][0]["scores"]["evidence"] = 4
        self.assertTrue(validate(r))
    def test_unknown_allowed_and_excluded(self):
        r = mk("1.0", SIX(2)); r["cases"][0]["scores"]["novelty"] = "unknown"
        self.assertEqual(validate(r), []); self.assertEqual(case_mean(r["cases"][0]), 2.0)
    def test_duplicate_ids(self):
        r = mk("1.0", SIX(2), SIX(2)); r["cases"][1]["id"] = "c0"
        self.assertIn("duplicate case ids", validate(r))
    def test_regression_rejected(self):
        res = compare(mk("1", SIX(2), SIX(2), SIX(2)), mk("2", SIX(3), SIX(3), SIX(1)))
        self.assertEqual(res["verdict"], "REJECT")
    def test_critical_defect_rejected(self):
        b, c = mk("1", SIX(1), SIX(1), SIX(1)), mk("2", SIX(3), SIX(3), SIX(3))
        c["cases"][0]["critical_defect"] = True
        self.assertEqual(compare(b, c)["verdict"], "REJECT")
    def test_no_improvement_rejected(self):
        self.assertEqual(compare(mk("1", SIX(2)), mk("2", SIX(2)))["verdict"], "REJECT")
    def test_small_sample_inconclusive(self):
        self.assertEqual(compare(mk("1", SIX(1)), mk("2", SIX(2)))["verdict"], "INCONCLUSIVE")
    def test_adopt_needs_enough_cases(self):
        n = 6
        res = compare(mk("1", *[SIX(1)]*n), mk("2", *[SIX(2)]*n))
        self.assertEqual(res["verdict"], "ADOPT"); self.assertLessEqual(res["p"], 0.05)
    def test_sign_test(self):
        self.assertEqual(sign_test_p(0, 0), 1.0); self.assertLessEqual(sign_test_p(6, 0), 0.05)
    def test_no_shared_cases(self):
        b = mk("1", SIX(2)); c = mk("2", SIX(3)); c["cases"][0]["id"] = "other"
        self.assertEqual(compare(b, c)["verdict"], "INVALID")

class JudgeThresholds(unittest.TestCase):
    """The judge's own thresholds.

    A mutation test on 2026-11-29 changed `p > 0.05` to `p > 0.95` in bench.py
    — the line separating ADOPT from INCONCLUSIVE for every change this project
    has ever made — and all 31 suites passed. The threshold that decides what
    ships had no guard. These pin it, in the source and in the arithmetic.
    """

    def setUp(self):
        import re
        self.re = re
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "bench.py"), encoding="utf-8") as fh:
            self.src = fh.read()

    def test_significance_threshold_is_five_percent(self):
        self.assertIn("p > 0.05", self.src,
                      "the ADOPT/INCONCLUSIVE threshold is not 0.05")

    def test_no_threshold_would_accept_noise(self):
        bad = self.re.search(r"p\s*>\s*0\.[5-9]", self.src)
        self.assertIsNone(bad, f"a threshold above 0.5 accepts noise: {bad}")

    def test_the_rejecting_verdicts_still_exist(self):
        for guard in ('regressions: verdict, why = "REJECT"',
                      'mean_d <= 0: verdict, why = "REJECT"',
                      'criticals: verdict, why = "REJECT"'):
            self.assertIn(guard, self.src, f"a REJECT path was removed: {guard}")

    def test_adopt_is_reachable_only_after_the_p_test(self):
        self.assertLess(self.src.index("INCONCLUSIVE"), self.src.index('"ADOPT"'))

    def test_the_arithmetic_the_verdict_rests_on(self):
        self.assertLessEqual(sign_test_p(6, 0), 0.05)
        self.assertGreater(sign_test_p(5, 0), 0.05)


class PostSelection(unittest.TestCase):
    """The sixth defect class: a statistic over a population the measured
    party, or an earlier gate of the same procedure, already filtered."""

    def _base(self, n=18, score=2):
        return {"cases": [{"id": f"c{i}", "scores": {k: score for k in bench.CRITERIA}}
                          for i in range(n)]}

    def test_a_candidate_may_not_omit_a_frozen_case(self):
        """Deleting the cases it does badly on turned REJECT into ADOPT."""
        base = self._base()
        cand = {"cases": [dict(c) for c in base["cases"]]}
        for c in cand["cases"][:6]:
            c["scores"] = {k: 3 for k in bench.CRITERIA}
        for c in cand["cases"][6:9]:
            c["scores"] = {k: 0 for k in bench.CRITERIA}
        self.assertEqual(bench.compare(base, cand)["verdict"], "REJECT")
        shrunk = {"cases": cand["cases"][:6] + cand["cases"][9:]}
        r = bench.compare(base, shrunk)
        self.assertEqual(r["verdict"], "REJECT", r["reason"])
        self.assertIn("omits", r["reason"])
        self.assertEqual(len(r["dropped_from_baseline"]), 3)

    def test_one_scorer_keystroke_is_not_an_improvement(self):
        """+1 on one criterion in 6 of 18 cases reached ADOPT at p=0.031."""
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        for c in cand["cases"][:6]:
            c["scores"][bench.CRITERIA[0]] = 3
        r = bench.compare(base, cand)
        self.assertEqual(r["verdict"], "INCONCLUSIVE", r["reason"])
        self.assertLess(r["mean_delta"], bench.MIN_EFFECT)

    def test_a_real_improvement_still_adopts(self):
        """The control: the magnitude gate must not reject everything."""
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        for c in cand["cases"][:6]:
            c["scores"] = {k: 3 for k in bench.CRITERIA}
        r = bench.compare(base, cand)
        self.assertEqual(r["verdict"], "ADOPT", r["reason"])

    def test_withdrawing_five_of_six_criteria_is_not_an_improvement(self):
        """Codex's decisive test. Case-level detection was the wrong
        granularity: with ONE criterion set to 3 and five to "unknown", the
        case still has a mean over its single survivor, so dropping five
        sixths of the measurement read as "ADOPT, mean +0.213 over 18 cases".
        """
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        for c in cand["cases"][:6]:
            c["scores"] = {bench.CRITERIA[0]: 3}
            c["scores"].update({k: "unknown" for k in bench.CRITERIA[1:]})
        r = bench.compare(base, cand)
        self.assertEqual(r["verdict"], "REJECT", r["reason"])
        self.assertEqual(len(r["withdrawn_cells"]), 6 * (len(bench.CRITERIA) - 1))
        # the acceptance criterion: the names are reported
        self.assertIn(f"{cand['cases'][0]['id']}.{bench.CRITERIA[1]}",
                      r["withdrawn_cells"])

    def test_one_withdrawn_cell_is_enough_to_reject(self):
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        for c in cand["cases"][:6]:
            c["scores"] = {k: 3 for k in bench.CRITERIA}
        cand["cases"][7]["scores"][bench.CRITERIA[2]] = "unknown"
        r = bench.compare(base, cand)
        self.assertEqual(r["verdict"], "REJECT", r["reason"])
        self.assertEqual(r["withdrawn_cells"],
                         [f"{cand['cases'][7]['id']}.{bench.CRITERIA[2]}"])

    def test_a_cell_the_baseline_never_scored_is_not_withdrawn(self):
        """The control: a criterion the BASELINE left unknown may stay unknown
        in the candidate. Only a cell that loses coverage counts."""
        base = self._base()
        base["cases"][0]["scores"][bench.CRITERIA[0]] = "unknown"
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        for c in cand["cases"][:6]:
            for k in bench.CRITERIA:
                if bench._scored(base["cases"][cand["cases"].index(c)], k):
                    c["scores"][k] = 3
        r = bench.compare(base, cand)
        self.assertEqual(r["withdrawn_cells"], [])

    def test_unknown_everywhere_is_the_same_as_deleting_the_case(self):
        """Codex's counterexample. On b298081 this returned
        "ADOPT, mean +0.256 over 15 cases" with all 18 ids present; the first
        fix turned it into a TypeError, which is the same defect with a
        traceback."""
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        for c in cand["cases"][:6]:
            c["scores"] = {k: 3 for k in bench.CRITERIA}
        for c in cand["cases"][6:9]:
            c["scores"] = {k: "unknown" for k in bench.CRITERIA}
        r = bench.compare(base, cand)
        self.assertEqual(r["verdict"], "REJECT", r["reason"])
        self.assertEqual(len(r["withdrawn_cells"]), 3 * len(bench.CRITERIA))
        self.assertEqual(r["dropped_from_baseline"], [])   # the ids are all there

    def test_a_partly_unknown_case_is_still_compared(self):
        """The control: 'unknown' on ONE criterion is legitimate, and the case
        must stay in the comparison rather than being swept out with the
        neutered ones."""
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        cand["cases"][0]["scores"][bench.CRITERIA[0]] = "unknown"
        r = bench.compare(base, cand)
        # one criterion unknown IS a withdrawn cell now, and that is the point
        self.assertEqual(len(r["withdrawn_cells"]), 1)
        self.assertEqual(r["verdict"], "REJECT")

    def test_an_all_unknown_candidate_does_not_crash(self):
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": {k: "unknown" for k in bench.CRITERIA}}
                          for c in base["cases"]]}
        r = bench.compare(base, cand)          # must not raise
        self.assertEqual(r["verdict"], "REJECT", r["reason"])
        self.assertIsNone(r["candidate_mean"])

    def test_the_noise_floor_is_derived_not_typed(self):
        self.assertAlmostEqual(bench.MIN_EFFECT, 1.0 / len(bench.CRITERIA))

    def test_the_adopt_reason_does_not_call_p_significance(self):
        """p is 2**(1-better) once the regression gate has run: a count."""
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        for c in cand["cases"][:6]:
            c["scores"] = {k: 3 for k in bench.CRITERIA}
        reason = bench.compare(base, cand)["reason"]
        self.assertNotIn("significant", reason)
        self.assertIn("not evidence about noise", reason)

    def test_worse_is_unreachable_at_the_p_branch(self):
        """Pin the fact itself: any worsened case is rejected before p is read,
        so a nonzero `worse` can never reach a verdict that mentions p."""
        base = self._base()
        cand = {"cases": [{"id": c["id"], "scores": dict(c["scores"])}
                          for c in base["cases"]]}
        cand["cases"][0]["scores"] = {k: 3 for k in bench.CRITERIA}
        cand["cases"][1]["scores"] = {k: 1 for k in bench.CRITERIA}
        r = bench.compare(base, cand)
        self.assertEqual(r["verdict"], "REJECT")
        self.assertGreater(r["worse"], 0)
        self.assertNotIn("p=", r["reason"])


if __name__ == "__main__": unittest.main()
