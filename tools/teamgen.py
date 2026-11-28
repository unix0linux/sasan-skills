"""Team generator — turns a goal into agent contracts that pass the governance checks.

Writes a mission file with role cards, dependencies, budgets and authority levels,
then validates it through orchestra.py. A generator whose output its own validator
rejects is worse than no generator, so that check runs every time.

  python3 teamgen.py "goal" [--budget 100] [--out mission.json]   |   --selftest
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from orchestra import validate as validate_mission

# role -> (what it owns, authority, share of budget, depends on)
ROLES = [
    ("research",    "gather evidence and name the unknowns",        "observe",    0.12, []),
    ("analysis",    "model the problem and state the assumptions",  "observe",    0.10, ["research"]),
    ("alternatives","produce genuinely different options",          "observe",    0.08, ["analysis"]),
    ("critic",      "attack the leading option and find its failure","observe",   0.08, ["alternatives"]),
    ("design",      "choose and specify, with acceptance criteria", "draft",      0.12, ["critic"]),
    ("build",       "produce the artifact",                         "reversible", 0.25, ["design"]),
    ("test",        "run the acceptance test and seek contrary evidence", "reversible", 0.15, ["build"]),
    ("deliver",     "report result, evidence, limits and next step","draft",      0.10, ["test"]),
]
def team(goal, budget=100.0, mission_id="m-001", units=None):
    chosen = [r for r in ROLES if not units or r[0] in units]
    scale = sum(r[3] for r in chosen) or 1.0
    tasks = [{"id": "root", "authority": "budgeted", "budget": budget,
              "acceptance": "every child task passed its own acceptance test"}]
    # allocate exactly: rounding each share independently can push the total a
    # cent over the parent budget, and the validator rightly rejects that
    allocs, spent = [], 0.0
    for i, (_, _, _, share, _) in enumerate(chosen):
        amt = round(budget * share / scale, 2) if i < len(chosen) - 1 else round(budget - spent, 2)
        allocs.append(amt); spent = round(spent + amt, 2)
    for (name, owns, auth, share, deps), alloc in zip(chosen, allocs):
        tasks.append({
            "id": name, "parent": "root", "authority": auth,
            "budget": alloc,
            "acceptance": f"{owns}; a reviewer can check it without asking the author",
            "depends_on": [d for d in deps if not units or d in units],
            "role_card": {"mission": owns, "forbidden": [
                "widening its own authority", "spending outside its budget",
                "sending anything to a real person without approval"],
                "escalate_when": "the acceptance test cannot be met inside the budget"}})
    return {"mission_id": mission_id, "goal": goal,
            "acceptance": "a real artifact exists, it was tested, and its limits are recorded",
            "status": "active",
            "caps": {"max_cost": int(budget), "max_agents": len(tasks) + 2,
                     "max_depth": 2, "max_retries": 2},
            "tasks": tasks}
def selftest():
    r = []
    def t(n, c): r.append((n, bool(c)))
    m = team("build a verified thing", 100.0)
    errs, plan = validate_mission(m)
    t("generated mission passes its own validator", errs == [])
    t("every task has an acceptance test", all(x.get("acceptance") for x in m["tasks"]))
    t("no child outranks its parent",
      all(x["authority"] in ("observe", "draft", "reversible") for x in m["tasks"][1:]))
    t("children stay inside the parent budget",
      sum(x["budget"] for x in m["tasks"][1:]) <= m["tasks"][0]["budget"] + 0.01)
    t("the dependency graph is acyclic and schedulable", len(plan["waves"]) >= 4)
    t("test comes after build", plan["waves"].index(["test"]) > plan["waves"].index(["build"]))
    t("a critic role exists and is independent of design",
      "critic" in [x["id"] for x in m["tasks"]] and
      "design" not in m["tasks"][[x["id"] for x in m["tasks"]].index("critic")].get("depends_on", []))
    small = team("small job", 40.0, units=["research", "design", "build", "test", "deliver"])
    t("a reduced team still validates", validate_mission(small)[0] == [])
    t("budget scales with the team, never exceeding the cap",
      sum(x["budget"] for x in small["tasks"][1:]) <= 40.01)
    t("every role card forbids widening its own authority",
      all("widening its own authority" in x["role_card"]["forbidden"] for x in m["tasks"][1:]))
    over = team("x", 100.0); over["tasks"][2]["authority"] = "broad"
    t("a tampered contract is rejected by the validator",
      any("exceeds parent" in e for e in validate_mission(over)[0]))
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    g = sum(1 for _, ok in r if ok)
    print(f"\n{g}/{len(r)} team generation properties verified")
    print("waves:", " -> ".join("+".join(x) for x in plan["waves"]))
    return g == len(r)
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("goal", nargs="?")
    ap.add_argument("--budget", type=float, default=100.0); ap.add_argument("--out")
    ap.add_argument("--selftest", action="store_true"); a = ap.parse_args()
    if a.selftest or not a.goal: sys.exit(0 if selftest() else 1)
    m = team(a.goal, a.budget)
    errs, plan = validate_mission(m)
    if errs: print("generated mission is invalid:", errs); sys.exit(1)
    txt = json.dumps(m, ensure_ascii=False, indent=1)
    if a.out: open(a.out, "w", encoding="utf-8").write(txt); print(f"wrote {a.out}")
    else: print(txt)
    print("\nwaves:", " -> ".join("+".join(x) for x in plan["waves"]), file=sys.stderr)
