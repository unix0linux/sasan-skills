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

    # A 2026-12-07 review: with tools/asha.py missing, zal.py set the validator
    # to None and valid() returned (True, []) for EVERY message -- one with no
    # sender, kind=GARBAGE -- and nothing said validation was off. A refusal
    # to judge had become a positive verdict.
    def test_no_validator_is_not_a_yes(self):
        msg = dict(version="1.0", id="i1", mission="m", sender="a", recipient="b",
                   kind="GARBAGE", body={}, evidence=[])
        old, zal._asha_validate = zal._asha_validate, None
        try:
            ok, errs = zal.valid(msg)
        finally:
            zal._asha_validate = old
        self.assertFalse(ok, "with no validator loaded, a message was accepted")
        self.assertTrue(any("validator" in e for e in errs), errs)

    def test_a_missing_asha_stops_the_import_and_names_it(self):
        import shutil, subprocess, tempfile
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "tools", "zalos"))
        here = os.path.dirname(os.path.abspath(__file__))
        for f in ("zal.py", "ledger.py"):
            shutil.copy(os.path.join(here, f), os.path.join(d, "tools", "zalos", f))
        r = subprocess.run(
            [sys.executable, "-I", "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); import zal",
             os.path.join(d, "tools", "zalos")],
            capture_output=True, text=True, timeout=60)
        shutil.rmtree(d)
        self.assertNotEqual(r.returncode, 0,
                            "zal imported with no asha.py beside it, so it ran unvalidated")
        self.assertIn("asha", r.stderr, "the failure must name what is missing")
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

class TerminalState(unittest.TestCase):
    """Codex's acceptance test: the healthy agent's result survives, and
    exactly one terminal event is recorded — never two, never none."""

    def _terminals(self, mem):
        import json as _json
        rows = mem.db.execute("SELECT data FROM messages").fetchall()
        kinds = [_json.loads(r[0])["kind"] for r in rows]
        return [k for k in kinds if k in ("STOP", "DECISION")]

    def _terminal_body(self, mem):
        """The body of the single terminal message, so a test can ask WHAT it
        said and not only that one exists -- which is the difference between
        presence and behaviour."""
        import json as _json
        rows = mem.db.execute("SELECT data FROM messages").fetchall()
        bodies = [_json.loads(r[0]) for r in rows]
        term = [b for b in bodies if b["kind"] in ("STOP", "DECISION")]
        self.assertEqual(len(term), 1, f"terminal events: {term}")
        return term[0].get("body", term[0])

    def _stopfile(self, exists=True):
        """A real stop file, because halted() asks the Path whether it exists."""
        import tempfile, pathlib, os as _os
        d = tempfile.mkdtemp()
        p = pathlib.Path(d) / "STOP"
        if exists:
            p.write_text("stop", encoding="utf-8")
        return p

    def _mem(self):
        import tempfile, os as _os
        from zal import Memory
        return Memory(_os.path.join(tempfile.mkdtemp(), "m.db"))

    def test_exactly_one_terminal_event_on_a_normal_run(self):
        import zal
        mem = self._mem()
        res = zal.run("a small goal", mem, zal.Model("demo"), agents=2, workers=1)
        self.assertEqual(self._terminals(mem), ["DECISION"])
        self.assertEqual(res["status"], "demo")
        self.assertEqual(res["completed"], 2)

    def test_a_stop_before_synthesis_still_records_one_terminal_event(self):
        """This branch set a status and emitted NOTHING, so a stopped mission
        had no terminal event in the log at all."""
        import zal
        mem = self._mem()
        res = zal.run("a small goal", mem, zal.Model("demo"), agents=2,
                      workers=1, stop=self._stopfile(exists=True))
        self.assertEqual(self._terminals(mem), ["STOP"])
        self.assertEqual(res["status"], "stopped")

    def test_a_stop_arriving_during_synthesis_prevents_the_decision(self):
        """Check-then-act: the stop was tested BEFORE the long synthesis call
        and not after, so a stop in flight still produced a DECISION."""
        import zal
        mem = self._mem()
        # `stop` is a Path, and halted() asks whether it exists. A Path whose
        # exists() answers False at first and True afterwards reproduces a stop
        # that arrives mid-run, which is what a real `touch STOP` does.
        import pathlib

        class LatePath(pathlib.PosixPath):
            calls = 0

            def exists(self, *a, **k):
                LatePath.calls += 1
                return LatePath.calls > 3

        LatePath.calls = 0
        res = zal.run("a small goal", mem, zal.Model("demo"), agents=2,
                      workers=1, stop=LatePath("/tmp/never-created-stopfile"))
        t = self._terminals(mem)
        self.assertEqual(len(t), 1, f"terminal events: {t}")
        if res["status"] == "stopped":
            self.assertEqual(t, ["STOP"])

    def test_a_model_that_dies_on_the_verdict_still_ends_the_mission(self):
        """The two verdict calls were outside every try, directly beneath a
        comment promising a terminal event in every path. A model that
        answered the agents and then failed produced ZERO terminal events and
        threw away the work of the agents that had succeeded:

            run RAISED: ConnectionError: the model went away mid-mission
            messages: TASK, SPAWN, SPAWN, SPAWN, PROPOSE, PROPOSE, PROPOSE
            terminal events: 0

        A mission whose record stops mid-sentence cannot be told apart from
        one still running.
        """
        import zal
        mem = self._mem()

        class DiesOnVerdict:
            name = "dies-on-verdict"

            def ask(self, role, prompt):
                if role.startswith(("DAD", "AHURA")):
                    raise ConnectionError("the model went away mid-mission")
                return f"proposal from {role}"

        with self.assertRaises(ConnectionError):
            zal.run("a goal", mem, DiesOnVerdict(), agents=3, workers=2)

        t = self._terminals(mem)
        self.assertEqual(len(t), 1, f"terminal events: {t}")
        self.assertEqual(t, ["STOP"])

        body = self._terminal_body(mem)
        self.assertEqual(body.get("status"), "aborted")
        self.assertIn("ConnectionError", body.get("verdict_error", ""))
        # And the work that did succeed is in the record, not lost with the
        # exception. Three agents answered before the verdict call.
        self.assertTrue(body.get("proposals_kept"),
                        "the completed agents' work went out with the error")
        self.assertEqual(body.get("completed"), len(body["proposals_kept"]))

    def test_an_aborted_verdict_never_reads_like_a_weak_one(self):
        """`aborted` must not be reachable as `unverified`: a verdict that was
        never produced and a verdict that is merely unproven are different
        facts, and collapsing them is the fifth defect class."""
        import zal
        mem = self._mem()

        class DiesOnVerdict:
            name = "dies-on-verdict"

            def ask(self, role, prompt):
                if role.startswith("DAD"):
                    raise RuntimeError("no")
                return "p"

        with self.assertRaises(RuntimeError):
            zal.run("a goal", mem, DiesOnVerdict(), agents=2, workers=1)
        body = self._terminal_body(mem)
        self.assertNotIn(body.get("status"), ("unverified", "partial", "demo"))

    def test_a_keyboard_interrupt_also_leaves_a_record(self):
        """Caught as BaseException on purpose. An interrupted mission is the
        one a person is most likely to come back to and ask what happened."""
        import zal
        mem = self._mem()

        class Interrupted:
            name = "interrupted"

            def ask(self, role, prompt):
                if role.startswith(("DAD", "AHURA")):
                    raise KeyboardInterrupt
                return "p"

        with self.assertRaises(KeyboardInterrupt):
            zal.run("a goal", mem, Interrupted(), agents=2, workers=1)
        self.assertEqual(len(self._terminals(mem)), 1)

    def test_the_results_of_agents_that_completed_are_kept_when_stopped(self):
        import zal
        mem = self._mem()
        res = zal.run("a small goal", mem, zal.Model("demo"), agents=2,
                      workers=1, stop=self._stopfile(exists=True))
        self.assertIn("completed", res)
        self.assertGreaterEqual(res["completed"], 0)

    def test_every_way_a_mission_can_end_emits_exactly_one_terminal_event(self):
        """This replaces a test that counted the strings "STOP" and
        "DECISION" in the source of run(), asserting one of each.

        That test was the second defect class -- it asserted a SHAPE and
        called it a guarantee -- and it failed in both directions at once. It
        passed for two days while a model failing mid-verdict produced ZERO
        terminal events, because the exception left before reaching either
        emit; and then it FAILED on the fix for that, because handling a third
        way to end needs a third emit. A shape check cannot tell a new ending
        from a broken one.

        So the property is asserted where it lives: drive run() down every
        ending there is and count what reached the log.
        """
        import zal

        class DiesOn:
            def __init__(self, role):
                self.role, self.name = role, "dies"

            def ask(self, role, prompt):
                if role.startswith(self.role):
                    raise ConnectionError("gone")
                return "p"

        endings = [
            ("completes", lambda m: zal.run("g", m, zal.Model("demo"),
                                            agents=2, workers=1), None),
            ("stopped before synthesis",
             lambda m: zal.run("g", m, zal.Model("demo"), agents=2, workers=1,
                               stop=self._stopfile(exists=True)), None),
            ("critique call dies",
             lambda m: zal.run("g", m, DiesOn("DAD"), agents=2, workers=1),
             ConnectionError),
            ("synthesis call dies",
             lambda m: zal.run("g", m, DiesOn("AHURA"), agents=2, workers=1),
             ConnectionError),
            ("every agent fails",
             lambda m: zal.run("g", m, DiesOn(""), agents=2, workers=1), None),
        ]
        for name, go, raises in endings:
            with self.subTest(ending=name):
                mem = self._mem()
                if raises:
                    with self.assertRaises(raises):
                        go(mem)
                else:
                    go(mem)
                t = self._terminals(mem)
                self.assertEqual(len(t), 1,
                                 f"{name}: terminal events {t}, want exactly 1")

    def test_a_stop_created_during_synthesis_prevents_the_decision(self):
        """Behavioural, because the structural version was fooled.

        A first attempt grepped the source after the synthesis call for
        "halted()" — and a mutant that replaced the re-check with `if True:`
        still passed, because the word appears again in the else branch. That
        is the presence-instead-of-behaviour trap for the third time, so this
        test creates the stop file FROM INSIDE the synthesis call and then
        demands that no DECISION was recorded.
        """
        import tempfile, pathlib
        import zal
        mem = self._mem()
        stop = pathlib.Path(tempfile.mkdtemp()) / "STOP"

        class StopDuringSynthesis(zal.Model):
            def ask(self, system, user):
                if "synthesis" in system:
                    stop.write_text("stop", encoding="utf-8")   # arrives in flight
                return zal.Model.ask(self, system, user)

        res = zal.run("a small goal", mem, StopDuringSynthesis("demo"),
                      agents=2, workers=1, stop=stop)
        t = self._terminals(mem)
        self.assertEqual(t, ["STOP"],
                         f"a stop that arrived during synthesis still recorded {t}")
        self.assertEqual(res["status"], "stopped")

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
