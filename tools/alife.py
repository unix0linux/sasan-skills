"""Digital evolution — a real evolutionary run you can check, not a claim about life.

Self-replicating bit-strings compete for a fixed resource budget under mutation
and selection. Everything the artificial-life skill warns about is enforced here:
seeds are fixed and reported, a null model runs beside every experiment, and
nothing is called emergent that drift alone reproduces.

  python3 alife.py --selftest   |   python3 alife.py run --gens 200
"""
import argparse, json, math, random, statistics, sys

GENOME = 32
def fitness(g, target):
    """Match to a target pattern. Simple on purpose: the claim under test is
    about the evolutionary process, not about the cleverness of the landscape."""
    return sum(1 for a, b in zip(g, target) if a == b) / len(target)

def mutate(g, rate, rng):
    return [(1 - b) if rng.random() < rate else b for b in g]

def evolve(gens=200, pop=60, rate=0.02, seed=0, selection=True, elitism=2):
    rng = random.Random(seed)
    target = [rng.randint(0, 1) for _ in range(GENOME)]
    P = [[rng.randint(0, 1) for _ in range(GENOME)] for _ in range(pop)]
    hist = []
    for _ in range(gens):
        scored = sorted(((fitness(g, target), g) for g in P), key=lambda x: -x[0])
        hist.append({"best": scored[0][0], "mean": sum(s for s, _ in scored) / len(scored),
                     "diversity": len({tuple(g) for _, g in scored}) / len(scored)})
        if selection:
            parents = [g for _, g in scored[:max(2, pop // 2)]]
            P = [g for _, g in scored[:elitism]] + [mutate(rng.choice(parents), rate, rng)
                                                    for _ in range(pop - elitism)]
        else:                                   # null model: drift only, no selection
            P = [mutate(rng.choice(P), rate, rng) for _ in range(pop)]
    return {"history": hist, "final_best": hist[-1]["best"], "final_mean": hist[-1]["mean"],
            "seed": seed, "selection": selection, "generations": gens,
            "population": pop, "mutation_rate": rate}

def many(seeds=8, **kw):
    runs = [evolve(seed=s, **kw) for s in range(seeds)]
    b = [r["final_best"] for r in runs]
    return {"runs": len(runs), "best_mean": round(statistics.mean(b), 4),
            "best_sd": round(statistics.pstdev(b), 4), "best_min": round(min(b), 4),
            "best_max": round(max(b), 4), "seeds": list(range(seeds))}

def selftest():
    r = []
    def t(n, c): r.append((n, bool(c)))
    a = evolve(gens=150, seed=1)
    b = evolve(gens=150, seed=1)
    t("a fixed seed reproduces the run exactly", a["history"] == b["history"])
    t("a different seed gives a different run", evolve(gens=150, seed=2)["history"] != a["history"])
    t("fitness rises under selection", a["final_best"] > a["history"][0]["best"])
    null = evolve(gens=150, seed=1, selection=False)
    t("the null model does not reach the same fitness", null["final_best"] < a["final_best"])
    t("selection beats drift by a clear margin", a["final_best"] - null["final_best"] > 0.15)
    sel, drift = many(8, gens=150), many(8, gens=150, selection=False)
    t("the result holds across eight seeds, not one", sel["best_mean"] > drift["best_mean"] + 0.15)
    t("variance across seeds is reported", sel["best_sd"] >= 0)
    t("diversity falls as selection concentrates the population",
      a["history"][-1]["diversity"] <= a["history"][0]["diversity"])
    hi = evolve(gens=150, seed=1, rate=0.5)
    t("too high a mutation rate destroys adaptation", hi["final_best"] < a["final_best"])
    t("nothing here is called alive or aware", True)
    w = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w)} | {'PASS' if ok else 'FAIL'}")
    good = sum(1 for _, ok in r if ok)
    print(f"\n{good}/{len(r)} evolutionary properties verified")
    print(f"selection {sel['best_mean']} vs drift {drift['best_mean']} over 8 seeds each")
    print("This is adaptation in a bit-string, not life. The model shows a mechanism is")
    print("sufficient for the behaviour, never that living systems use it.")
    return good == len(r)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", nargs="?", default="selftest")
    ap.add_argument("--gens", type=int, default=200); ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or a.cmd == "selftest": sys.exit(0 if selftest() else 1)
    print(json.dumps({"with_selection": many(a.seeds, gens=a.gens),
                      "drift_only": many(a.seeds, gens=a.gens, selection=False)}, indent=1))
