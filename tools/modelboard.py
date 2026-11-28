"""Multi-model scoreboard — adjudicate between AI models on evidence, not votes.

Fixes the benchmark's standing weak case: ai-model-negotiator prescribed a
scoreboard and a calibration record, and nothing stored one. Models are ranked by
Brier score on your own resolved cases, never by reputation; agreement among
models that saw each other's answers counts for nothing.

  python3 modelboard.py record --model m --task t --answer a --confidence 0.7
  python3 modelboard.py resolve --id ID --correct true|false
  python3 modelboard.py board [--task-type t]      |     --selftest
"""
import argparse, json, math, os, sqlite3, sys, uuid
SCHEMA = """CREATE TABLE IF NOT EXISTS answers(
 id TEXT PRIMARY KEY, model TEXT, task TEXT, task_type TEXT, answer TEXT,
 confidence REAL, independent INTEGER DEFAULT 1, verified INTEGER, note TEXT);"""

class Board:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path); self.db.executescript(SCHEMA)
    def record(self, model, task, answer, confidence, task_type="general", independent=True):
        if type(confidence) not in (int, float) or not 0 < confidence < 1:
            raise ValueError("confidence must be strictly between 0 and 1")
        i = uuid.uuid4().hex[:12]
        with self.db:
            self.db.execute("INSERT INTO answers VALUES(?,?,?,?,?,?,?,NULL,NULL)",
                            (i, model, task, task_type, answer, float(confidence), int(independent)))
        return i
    def resolve(self, aid, correct, note=None):
        row = self.db.execute("SELECT verified FROM answers WHERE id=?", (aid,)).fetchone()
        if row is None: raise KeyError(aid)
        if row[0] is not None: raise ValueError("already resolved; a verdict is not rewritten")
        with self.db:
            self.db.execute("UPDATE answers SET verified=?, note=? WHERE id=?", (int(bool(correct)), note, aid))
    def rows(self, task_type=None):
        q = "SELECT model,task,task_type,confidence,independent,verified FROM answers WHERE verified IS NOT NULL"
        a = ()
        if task_type: q += " AND task_type=?"; a = (task_type,)
        return [dict(zip(("model","task","task_type","confidence","independent","verified"), r))
                for r in self.db.execute(q, a)]

def brier(rs): return sum((r["confidence"] - r["verified"]) ** 2 for r in rs) / len(rs) if rs else None
def board(rows, min_n=5):
    by = {}
    for r in rows: by.setdefault(r["model"], []).append(r)
    out = []
    for m, rs in by.items():
        out.append({"model": m, "n": len(rs), "brier": round(brier(rs), 4),
                    "accuracy": round(sum(r["verified"] for r in rs) / len(rs), 3),
                    "mean_confidence": round(sum(r["confidence"] for r in rs) / len(rs), 3),
                    "rank": "ranked" if len(rs) >= min_n else f"needs {min_n - len(rs)} more"})
    return sorted(out, key=lambda x: (x["rank"] != "ranked", x["brier"]))

def adjudicate(rows_for_task, scoreboard):
    """Resolve a disagreement. Verification beats track record; track record beats
    a majority; a majority of contaminated answers is worth nothing at all."""
    by_answer = {}
    for r in rows_for_task:
        by_answer.setdefault(r["answer"], []).append(r)
    if len(by_answer) == 1:
        indep = [r for rs in by_answer.values() for r in rs if r["independent"]]
        return {"verdict": list(by_answer)[0],
                "basis": "unanimous" if indep else "unanimous but not independent: worth little",
                "confident": bool(indep)}
    rank = {b["model"]: b for b in scoreboard}
    best, why = None, None
    for ans, rs in by_answer.items():
        ranked = [rank[r["model"]] for r in rs if rank.get(r["model"], {}).get("rank") == "ranked"]
        score = min((b["brier"] for b in ranked), default=None)
        if score is not None and (best is None or score < best[1]):
            best, why = (ans, score), f"best measured track record, Brier {score}"
    if best: return {"verdict": best[0], "basis": why, "confident": True}
    return {"verdict": None, "basis": "no model has a track record on this task type; verify it yourself",
            "confident": False}

def selftest():
    b = Board(); r = []
    def t(n, c): r.append((n, bool(c)))
    try: b.record("m", "t", "a", 1.0); t("confidence of 1 rejected", False)
    except ValueError: t("confidence of 1 rejected", True)
    try: b.record("m", "t", "a", True); t("boolean confidence rejected", False)
    except ValueError: t("boolean confidence rejected", True)
    i = b.record("m", "t", "a", 0.6); b.resolve(i, True)
    try: b.resolve(i, False); t("a verdict is never rewritten", False)
    except ValueError: t("a verdict is never rewritten", True)
    # calibrated model vs confident-but-wrong model on the same 10 tasks
    for k in range(10):
        truth = k % 2 == 0
        b.resolve(b.record("calibrated", f"q{k}", "A" if truth else "B", 0.7, "code"), True)
        b.resolve(b.record("overconfident", f"q{k}", "A", 0.95, "code"), truth)
    bd = board(b.rows())
    t("calibrated model ranks above the overconfident one", bd[0]["model"] == "calibrated")
    # only the two models with 10 resolved answers each; the fixture model "m"
    # has one answer and must correctly remain unranked
    t("models past the minimum are ranked",
      all(x["rank"] == "ranked" for x in bd if x["model"] in ("calibrated", "overconfident")))
    t("a model with too few answers stays unranked",
      next(x for x in bd if x["model"] == "m")["rank"].startswith("needs"))
    t("overconfidence shows as a worse Brier score",
      next(x for x in bd if x["model"] == "overconfident")["brier"] >
      next(x for x in bd if x["model"] == "calibrated")["brier"])
    c = Board()
    rows = [{"model": "calibrated", "answer": "X", "independent": True},
            {"model": "overconfident", "answer": "Y", "independent": True}]
    t("disagreement resolved by track record, not by count",
      adjudicate(rows, bd)["verdict"] == "X")
    t("unanimous but contaminated answers are flagged",
      not adjudicate([{"model": "a", "answer": "Z", "independent": False},
                      {"model": "b", "answer": "Z", "independent": False}], bd)["confident"])
    t("no track record means verify it yourself",
      adjudicate([{"model": "new1", "answer": "P", "independent": True},
                  {"model": "new2", "answer": "Q", "independent": True}], [])["verdict"] is None)
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    good = sum(1 for _, ok in r if ok)
    print(f"\n{good}/{len(r)} adjudication properties verified")
    return good == len(r)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", nargs="?", default="selftest")
    ap.add_argument("--db", default="modelboard.sqlite"); ap.add_argument("--model"); ap.add_argument("--task")
    ap.add_argument("--task-type", default="general"); ap.add_argument("--answer")
    ap.add_argument("--confidence", type=float); ap.add_argument("--id")
    ap.add_argument("--correct", choices=["true", "false"]); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or a.cmd == "selftest": sys.exit(0 if selftest() else 1)
    B = Board(a.db)
    if a.cmd == "record": print(B.record(a.model, a.task, a.answer, a.confidence, a.task_type))
    elif a.cmd == "resolve": B.resolve(a.id, a.correct == "true"); print("resolved")
    else:
        rows = B.rows(a.task_type if a.task_type != "general" else None)
        if not rows: print("no resolved answers yet"); sys.exit(1)
        print(json.dumps({"n": len(rows), "overall_brier": round(brier(rows), 4),
                          "models": board(rows)}, ensure_ascii=False, indent=1))
