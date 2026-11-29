"""ANUSHE ledger — predictions, resolutions, calibration and an agent scoreboard.

Extends ZAL OS where the benchmark said it was weakest: nothing in the collection
stored a prediction, resolved it, or scored anyone's track record. Pure stdlib,
SQLite, no network. Every number here comes from recorded outcomes, not opinion.

  python3 ledger.py predict  --db X --mission M --agent A --claim "..." --p 0.7 --due 2026-12-31
  python3 ledger.py resolve  --db X --id ID --outcome true|false
  python3 ledger.py score    --db X [--mission M]
  python3 ledger.py calib    --db X
"""
import argparse, json, sqlite3, sys, uuid
from datetime import date

SCHEMA = """
CREATE TABLE IF NOT EXISTS predictions(
  id TEXT PRIMARY KEY, mission TEXT, agent TEXT, claim TEXT,
  p REAL NOT NULL, due TEXT, created TEXT, evidence TEXT,
  outcome INTEGER, resolved TEXT, note TEXT);
CREATE INDEX IF NOT EXISTS idx_pred_mission ON predictions(mission);
"""

class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def predict(self, mission, agent, claim, p, due=None, evidence=None):
        if type(p) not in (int, float) or not 0.0 <= p <= 1.0:   # bool excluded by type()
            raise ValueError("p must be a probability between 0 and 1")
        if not claim or not str(claim).strip():
            raise ValueError("a prediction needs a claim")
        if p in (0.0, 1.0):
            raise ValueError("p of exactly 0 or 1 is not a forecast: no evidence can ever move it")
        pid = uuid.uuid4().hex[:12]
        with self.db:
            self.db.execute("INSERT INTO predictions VALUES(?,?,?,?,?,?,?,?,NULL,NULL,NULL)",
                            (pid, mission, agent, str(claim).strip(), float(p), due,
                             date.today().isoformat(), json.dumps(evidence or [], ensure_ascii=False)))
        return pid

    def resolve(self, pid, outcome, note=None):
        """Resolve once. The condition lives in the UPDATE, not above it.

        The previous version read the row, decided, and then wrote — three
        steps that are not one. Two connections could both pass the check
        before either committed, and the second write won: the stored outcome
        became whichever process finished last, while the code's own error
        message promised that a resolution is never rewritten. Reproduced on
        2026-11-29 with two SQLite connections and the interleaving spelled
        out, after a plain concurrent run had failed to hit the window — which
        is why "it held when I tried it" is not evidence here.

        `outcome IS NULL` in the WHERE clause makes the check and the write one
        statement, which SQLite executes atomically. rowcount then says which
        caller won, and the loser is refused rather than silently overwriting.
        """
        if self.db.execute("SELECT 1 FROM predictions WHERE id=?", (pid,)).fetchone() is None:
            raise KeyError(f"no prediction {pid}")
        with self.db:
            cur = self.db.execute(
                "UPDATE predictions SET outcome=?, resolved=?, note=? "
                "WHERE id=? AND outcome IS NULL",
                (1 if outcome else 0, date.today().isoformat(), note, pid))
        if cur.rowcount == 0:
            raise ValueError(f"{pid} is already resolved; a resolution is not rewritten")

    def resolved(self, mission=None):
        q = "SELECT id,mission,agent,claim,p,outcome FROM predictions WHERE outcome IS NOT NULL"
        a = ()
        if mission: q += " AND mission=?"; a = (mission,)
        return [dict(zip(("id","mission","agent","claim","p","outcome"), r))
                for r in self.db.execute(q, a)]

def brier(rows):
    """Mean squared error of probabilistic forecasts. 0 is perfect, 0.25 is always-50%."""
    return sum((r["p"] - r["outcome"]) ** 2 for r in rows) / len(rows) if rows else None

def skill_vs_base_rate(rows):
    """Brier skill score against the base rate: >0 beats always predicting the base rate."""
    if len(rows) < 2: return None
    base = sum(r["outcome"] for r in rows) / len(rows)
    ref = sum((base - r["outcome"]) ** 2 for r in rows) / len(rows)
    return None if ref == 0 else 1 - brier(rows) / ref

def calibration(rows, bins=5):
    """Per-bin predicted vs observed frequency. Overconfidence shows as predicted > observed."""
    out = []
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        sel = [r for r in rows if (lo <= r["p"] < hi) or (i == bins - 1 and r["p"] == 1.0)]
        if sel:
            out.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(sel),
                        "predicted": round(sum(r["p"] for r in sel) / len(sel), 3),
                        "observed": round(sum(r["outcome"] for r in sel) / len(sel), 3)})
    return out

def scoreboard(rows):
    """Per-agent track record. Fewer than 5 resolved predictions is not a track record."""
    agents = {}
    for r in rows: agents.setdefault(r["agent"], []).append(r)
    out = []
    for a, rs in agents.items():
        out.append({"agent": a, "n": len(rs), "brier": round(brier(rs), 4),
                    "hit_rate": round(sum(r["outcome"] for r in rs) / len(rs), 3),
                    "mean_confidence": round(sum(r["p"] for r in rs) / len(rs), 3),
                    "status": "ranked" if len(rs) >= 5 else "too few to rank"})
    return sorted(out, key=lambda x: (x["status"] != "ranked", x["brier"]))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["predict","resolve","score","calib"])
    ap.add_argument("--db", default="anushe.sqlite"); ap.add_argument("--mission", default="")
    ap.add_argument("--agent", default=""); ap.add_argument("--claim", default="")
    ap.add_argument("--p", type=float); ap.add_argument("--due"); ap.add_argument("--id")
    ap.add_argument("--outcome", choices=["true","false"]); ap.add_argument("--note")
    a = ap.parse_args(); L = Ledger(a.db)
    if a.cmd == "predict":
        print(L.predict(a.mission, a.agent, a.claim, a.p, a.due))
    elif a.cmd == "resolve":
        L.resolve(a.id, a.outcome == "true", a.note); print("resolved", a.id)
    else:
        rows = L.resolved(a.mission or None)
        if not rows: print("no resolved predictions yet"); sys.exit(1)
        if a.cmd == "score":
            print(json.dumps({"n": len(rows), "brier": round(brier(rows), 4),
                              "skill_vs_base_rate": (lambda s: round(s,4) if s is not None else None)(skill_vs_base_rate(rows)),
                              "agents": scoreboard(rows)}, ensure_ascii=False, indent=1))
        else:
            print(json.dumps(calibration(rows), ensure_ascii=False, indent=1))

if __name__ == "__main__": main()
