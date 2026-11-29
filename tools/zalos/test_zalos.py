import unittest, sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ledger import Ledger, brier, calibration, scoreboard, skill_vs_base_rate
import zal

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False).name
        self.L = Ledger(self.f)
    def test_predict_resolve(self):
        pid = self.L.predict("m", "a", "it rains", 0.7)
        self.L.resolve(pid, True)
        self.assertEqual(len(self.L.resolved("m")), 1)
    def test_bool_probability_rejected(self):
        with self.assertRaises(ValueError): self.L.predict("m", "a", "x", True)
    def test_out_of_range(self):
        with self.assertRaises(ValueError): self.L.predict("m", "a", "x", 1.2)
    def test_certainty_rejected(self):
        with self.assertRaises(ValueError): self.L.predict("m", "a", "x", 1.0)
        with self.assertRaises(ValueError): self.L.predict("m", "a", "x", 0.0)
    def test_empty_claim_rejected(self):
        with self.assertRaises(ValueError): self.L.predict("m", "a", "  ", 0.5)
    def test_no_double_resolution(self):
        pid = self.L.predict("m", "a", "x", 0.6); self.L.resolve(pid, True)
        with self.assertRaises(ValueError): self.L.resolve(pid, False)
    def test_unknown_id(self):
        with self.assertRaises(KeyError): self.L.resolve("nope", True)
    def test_brier_perfect_and_worst(self):
        self.assertAlmostEqual(brier([{"p":0.9,"outcome":1}]), 0.01, places=6)
        self.assertAlmostEqual(brier([{"p":0.9,"outcome":0}]), 0.81, places=6)
    def test_overconfidence_is_punished(self):
        good = [{"agent":"g","p":0.6,"outcome":1} for _ in range(5)]
        bad  = [{"agent":"b","p":0.99,"outcome":0} for _ in range(5)]
        s = {x["agent"]: x for x in scoreboard(good + bad)}
        self.assertLess(s["g"]["brier"], s["b"]["brier"])
    def test_too_few_not_ranked(self):
        self.assertEqual(scoreboard([{"agent":"x","p":0.5,"outcome":1}])[0]["status"], "too few to rank")
    def test_calibration_detects_overconfidence(self):
        rows = [{"p":0.9,"outcome":0} for _ in range(8)] + [{"p":0.9,"outcome":1} for _ in range(2)]
        b = calibration(rows)[-1]
        self.assertGreater(b["predicted"], b["observed"])
    def test_skill_none_when_all_same_outcome(self):
        self.assertIsNone(skill_vs_base_rate([{"p":0.5,"outcome":1},{"p":0.5,"outcome":1}]))

class OSTests(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False).name
        self.m = zal.Memory(self.f)
    def test_demo_mission_runs(self):
        r = zal.run("test goal", self.m, zal.Model("demo"), agents=4, workers=2)
        self.assertEqual(r["status"], "demo"); self.assertEqual(r["completed"], 4)
        self.assertGreaterEqual(len(self.m.history(r["mission"])), 6)
    def test_validator_adapter_accepts_both_shapes(self):
        msg = dict(version="1.0", id="i1", mission="m", sender="a", recipient="b",
                   kind="TASK", body={}, evidence=[])
        old, zal._asha_validate = zal._asha_validate, lambda m: True
        self.assertTrue(zal.valid(msg)[0])
        zal._asha_validate = lambda m: []          # MIRAS shape: empty list means valid
        self.assertTrue(zal.valid(msg)[0])
        zal._asha_validate = lambda m: ["bad kind"]
        self.assertFalse(zal.valid(msg)[0])
        zal._asha_validate = old
    def test_predictions_recorded(self):
        r = zal.run("goal", self.m, zal.Model("demo"), agents=3, workers=2, confidence=0.6)
        self.assertEqual(len(r["predictions"]), 3)
    def test_limits_enforced(self):
        with self.assertRaises(ValueError): zal.run("", self.m, zal.Model("demo"))
        with self.assertRaises(ValueError): zal.run("g", self.m, zal.Model("demo"), agents=0)
        with self.assertRaises(ValueError): zal.run("g", self.m, zal.Model("demo"), workers=99)
    def test_stop_file_halts(self):
        import tempfile as tf, os
        s = tf.NamedTemporaryFile(delete=False).name
        r = zal.run("goal", self.m, zal.Model("demo"), agents=6, workers=2, stop=s)
        self.assertEqual(r["status"], "stopped"); os.remove(s)
    def test_weight_defaults_unranked(self):
        w, why = zal.prior_weight(self.m, "nobody")
        self.assertEqual((w, why), (1.0, "unranked"))

class ResolveOnceUnderConcurrency(unittest.TestCase):
    """The invariant the code promises in its own error message.

    Codex found this by mutation on 2026-11-29: each path had a valid guard,
    but check-then-act across two connections violated "a resolution is not
    rewritten". A plain concurrent run did NOT hit the window — the first
    attempt to reproduce it passed — so this test spells the interleaving out
    rather than relying on a race to lose.
    """

    def setUp(self):
        import tempfile
        self.td = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.td.name, "l.db")

    def tearDown(self):
        self.td.cleanup()

    def test_two_connections_cannot_both_resolve(self):
        a = Ledger(self.db)
        pid = a.predict("m", "ag", "c", 0.6, "2026-12-13")
        A, B = Ledger(self.db), Ledger(self.db)
        A.resolve(pid, True)
        with self.assertRaises(ValueError):
            B.resolve(pid, False)
        import sqlite3
        got = sqlite3.connect(self.db).execute(
            "SELECT outcome FROM predictions WHERE id=?", (pid,)).fetchone()[0]
        self.assertEqual(got, 1, "the second resolve overwrote the first")

    def test_the_condition_is_in_the_write_not_above_it(self):
        import inspect
        src = inspect.getsource(Ledger.resolve)
        self.assertIn("outcome IS NULL", src,
                      "the check must be part of the UPDATE, not a prior SELECT")
        self.assertIn("rowcount", src,
                      "the caller that lost must be told, via rowcount")

    def test_an_unknown_id_is_still_a_KeyError(self):
        with self.assertRaises(KeyError):
            Ledger(self.db).resolve("nope", True)


    def test_an_agent_exception_is_recorded_not_reraised(self):
        """The handler that records a failure must not be able to fail.

        It emitted a RESULT with no evidence, which the ASHA validator
        rejects, so every model failure surfaced as an uncaught ValueError
        from inside the except block — and the real cause (a refused
        connection to a local model) was never named.
        """
        import tempfile, os as _os
        from zal import Memory
        d = tempfile.mkdtemp()
        mem = Memory(_os.path.join(d, "m.db"))
        try:
            raise ConnectionRefusedError("[Errno 111] Connection refused")
        except Exception as e:
            mem.emit("m1", "agent-0001", "ZAL", "RESULT", {"error": str(e)},
                     evidence=[f"exception:{type(e).__name__}"])
        rows = mem.db.execute("SELECT data FROM messages").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertIn("Connection refused", rows[0][0])

    def test_a_result_with_no_evidence_is_still_refused(self):
        """The control: the validator must not have been loosened to fix it."""
        import tempfile, os as _os
        from zal import Memory
        mem = Memory(_os.path.join(tempfile.mkdtemp(), "m.db"))
        with self.assertRaises(ValueError):
            mem.emit("m1", "a", "ZAL", "RESULT", {"error": "x"})

class PostSelectionLedger(unittest.TestCase):
    """`due` was written on every prediction and read by nothing, so not
    resolving a prediction was free and invisible, and the forecaster set the
    denominator after the outcomes were known."""

    def setUp(self):
        import tempfile, os as _os
        self.db = _os.path.join(tempfile.mkdtemp(), "l.sqlite")
        self.L = Ledger(self.db)

    def test_overdue_predictions_are_findable(self):
        kept = self.L.predict("m", "me", "a claim that came due", 0.7, "2020-01-01")
        self.L.predict("m", "me", "another that came due", 0.7, "2020-01-01")
        future = self.L.predict("m", "me", "not due yet", 0.7, "2999-01-01")
        od = [r["id"] for r in self.L.overdue("m")]
        self.assertEqual(len(od), 2)
        self.assertIn(kept, od)
        self.assertNotIn(future, od)

    def test_resolving_removes_it_from_overdue(self):
        pid = self.L.predict("m", "me", "c", 0.7, "2020-01-01")
        self.assertEqual(len(self.L.overdue("m")), 1)
        self.L.resolve(pid, True)
        self.assertEqual(self.L.overdue("m"), [])

    def test_a_prediction_with_no_due_date_is_not_counted_overdue(self):
        """The control: `overdue` must not sweep in every open prediction."""
        self.L.predict("m", "me", "no due date", 0.7, None)
        self.assertEqual(self.L.overdue("m"), [])

    def test_the_scored_fraction_of_due_is_what_it_claims(self):
        for i in range(10):
            pid = self.L.predict("m", "me", f"c{i}", 0.7, "2020-01-01")
            if i < 2:
                self.L.resolve(pid, True)
        resolved, od = self.L.resolved("m"), self.L.overdue("m")
        self.assertEqual((len(resolved), len(od)), (2, 8))
        self.assertAlmostEqual(len(resolved) / (len(resolved) + len(od)), 0.2)


if __name__ == "__main__": unittest.main()
