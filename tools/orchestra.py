"""ORCHESTRA — validator for an AUTOGENESIS mission: agent contracts and the task graph.

Turns the governance rules into checks that actually run:
  * the dependency graph is a DAG (cycles are rejected, with the cycle named)
  * a child's authority never exceeds its parent's
  * children's budgets never exceed the parent's share
  * total cost, agent count, depth and retries stay within the mission caps
  * every task has an acceptance test
  * nothing may spawn once the mission is stopped
Reports the ready queue and the parallel execution waves.

  python3 orchestra.py mission.json
"""
import json, sys
from collections import defaultdict

LEVELS = ["observe", "draft", "reversible", "budgeted", "broad"]  # ascending authority

def validate(m):
    e = []
    if not isinstance(m, dict): return ["mission must be an object"], {}
    for k in ("mission_id", "goal", "acceptance"):
        if not isinstance(m.get(k), str) or not m[k].strip(): e.append(f"missing {k}")
    caps = m.get("caps")
    if not isinstance(caps, dict): e.append("missing caps"); caps = {}
    for k in ("max_cost", "max_agents", "max_depth", "max_retries"):
        v = caps.get(k)
        if type(v) is not int or v < 0: e.append(f"caps.{k} must be a non-negative integer")
    tasks = m.get("tasks")
    if not isinstance(tasks, list) or not tasks: return e + ["tasks must be a non-empty list"], {}

    by_id, children = {}, defaultdict(list)
    for i, t in enumerate(tasks):
        if not isinstance(t, dict): e.append(f"task {i} must be an object"); continue
        tid = t.get("id")
        if not isinstance(tid, str) or not tid.strip(): e.append(f"task {i}: missing id"); continue
        if tid in by_id: e.append(f"duplicate task id: {tid}"); continue
        by_id[tid] = t
        if not t.get("acceptance"): e.append(f"{tid}: no acceptance test")
        if t.get("authority") not in LEVELS: e.append(f"{tid}: authority must be one of {LEVELS}")
        if type(t.get("budget")) not in (int, float) or t.get("budget", -1) < 0:
            e.append(f"{tid}: budget must be a non-negative number")
        if t.get("parent"): children[t["parent"]].append(tid)
    for tid, t in by_id.items():
        p = t.get("parent")
        if p and p not in by_id: e.append(f"{tid}: parent {p} does not exist")
        for d in t.get("depends_on", []) or []:
            if d not in by_id: e.append(f"{tid}: depends on unknown task {d}")

    # authority and budget must not grow downward
    for pid, kids in children.items():
        if pid not in by_id: continue
        p = by_id[pid]
        if p.get("authority") in LEVELS:
            for c in kids:
                ca, pa = by_id[c].get("authority"), p["authority"]
                if ca in LEVELS and LEVELS.index(ca) > LEVELS.index(pa):
                    e.append(f"{c}: authority '{ca}' exceeds parent {pid} '{pa}'")
        tot = sum(by_id[c].get("budget", 0) for c in kids if isinstance(by_id[c].get("budget"), (int, float)))
        if isinstance(p.get("budget"), (int, float)) and tot > p["budget"]:
            e.append(f"children of {pid} budget {tot} exceeds parent budget {p['budget']}")

    # cycles
    WHITE, GREY, BLACK = 0, 1, 2
    color, stack = defaultdict(int), []
    def dfs(n):
        color[n] = GREY; stack.append(n)
        for d in by_id[n].get("depends_on", []) or []:
            if d not in by_id: continue
            if color[d] == GREY:
                e.append("cycle: " + " -> ".join(stack[stack.index(d):] + [d])); return True
            if color[d] == WHITE and dfs(d): return True
        color[n] = BLACK; stack.pop(); return False
    for n in list(by_id):
        if color[n] == WHITE and dfs(n): break

    # depth
    def depth(tid, seen=None):
        seen = seen or set()
        p = by_id[tid].get("parent")
        if not p or p not in by_id or p in seen: return 0
        return 1 + depth(p, seen | {tid})
    if caps.get("max_depth") is not None:
        for tid in by_id:
            if depth(tid) > caps["max_depth"]:
                e.append(f"{tid}: depth {depth(tid)} exceeds caps.max_depth {caps['max_depth']}")
    if caps.get("max_agents") is not None and len(by_id) > caps["max_agents"]:
        e.append(f"{len(by_id)} tasks exceed caps.max_agents {caps['max_agents']}")
    # A task cycle in the `parent` chain is itself invalid: nothing can be its
    # own ancestor. It also used to be invisible. The budget cap below sums the
    # ROOT tasks, and in a parent cycle every task has a parent, so the sum ran
    # over the empty set, reported root_budget 0, and never compared anything
    # to max_cost. Two tasks of 10 each validated clean under a cap of 1.
    for tid in by_id:
        seen, cur = {tid}, by_id[tid].get("parent")
        while cur in by_id:
            if cur in seen:
                e.append(f"{tid}: parent chain is a cycle through {cur}")
                break
            seen.add(cur)
            cur = by_id[cur].get("parent")

    roots = [t for t in by_id.values() if not t.get("parent")]
    total = sum(t["budget"] for t in roots
                if isinstance(t.get("budget"), (int, float)))
    # The cap is only meaningful if there was something to apply it to. An
    # empty root set with tasks present means the sum above measured nothing,
    # and silently passing is how the cycle got through in the first place.
    if by_id and not roots:
        e.append(f"{len(by_id)} task(s) and no root task: "
                 f"caps.max_cost could not be applied to anything")
    if caps.get("max_cost") is not None and total > caps["max_cost"]:
        e.append(f"root budget {total} exceeds caps.max_cost {caps['max_cost']}")
    for tid, t in by_id.items():
        r = t.get("retries", 0)
        if caps.get("max_retries") is not None and isinstance(r, int) and r > caps["max_retries"]:
            e.append(f"{tid}: retries {r} exceed caps.max_retries {caps['max_retries']}")
    if m.get("status") == "stopped":
        for tid, t in by_id.items():
            if t.get("state") in (None, "pending", "ready", "running"):
                e.append(f"{tid}: mission is stopped, no task may remain runnable")

    waves, done, remaining = [], set(), dict(by_id)
    while remaining:
        ready = [t for t in remaining if all(d in done for d in (remaining[t].get("depends_on") or []))]
        if not ready: break   # cycle already reported
        waves.append(sorted(ready))
        for t in ready: done.add(t); remaining.pop(t)
    return e, {"tasks": len(by_id), "waves": waves, "root_budget": total,
               "max_parallel": max((len(w) for w in waves), default=0)}

if __name__ == "__main__":
    if len(sys.argv) < 2: print(__doc__); sys.exit(2)
    errs, plan = validate(json.load(open(sys.argv[1], encoding="utf-8")))
    print(json.dumps({"valid": not errs, "errors": errs, "plan": plan}, ensure_ascii=False, indent=2))
    sys.exit(bool(errs))
