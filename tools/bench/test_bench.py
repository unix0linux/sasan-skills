import unittest, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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


if __name__ == "__main__": unittest.main()
