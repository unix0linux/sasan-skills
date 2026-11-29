"""ZAL-CORE — the operator interface and mission router of ZAL OS.

Boots to one question: what do you want created? Turns the answer into a mission
with acceptance criteria, routes it to the organs that exist, and records every
step as an ASHA message in ANUSHE. It never claims an organ it does not have.

  python3 zalcore.py              interactive
  python3 zalcore.py --status     what is really available on this machine
  python3 zalcore.py --mission "goal"   one non-interactive mission
"""
import argparse, json, os, shutil, subprocess, sys, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent          # tools/zalos/ in the repository
# organ paths below are relative to the tool root: tools/ beside this file in the
# repository, or /opt/zal/tools in the live image where zalcore.py is copied flat.
TOOLS = [HERE.parent, Path("/opt/zal/tools"), HERE / "tools"]
def tool(name):
    for t in TOOLS:
        p = t / name
        if p.exists(): return p
    return None

# organ -> (tool file, what it does, is it verified)
ORGANS = {
    "AHURA":     (None,              "core command and routing",                 "this process"),
    "ASHA":      ("asha.py",         "agent language and message validation",    "15 protocol cases"),
    "SIMORGH":   ("zalos/zal.py",    "multi-agent missions with a track record", "18 tests"),
    "ANUSHE":    ("zalos/ledger.py", "durable memory and calibrated predictions","18 tests"),
    "JAVIDAN":   ("javidan/javidan2.py",      "identity, signed backup, recovery test",   "15 tests"),
    "FARSHGARD": ("bench.py",        "measured evolution, adopt only if proven", "12 tests"),
    "DAD":       ("orchestra.py",    "authority, budget and task-graph limits",  "22 tests"),
    "KAVEH":     ("kaveh.py",        "anatomy of binaries and systems",          "12 tests"),
    "JAMSHID":   ("liveiso/verify.py","image and tool factory",                  "8 image checks"),
    "ARASH":     ("libcheck.py",     "research sources, verified by calling them","12/15 endpoints"),
    "KAYHAN":    ("space_check.py",  "physical and engineering simulation",      "7/7 figures"),
}

def status():
    rows = []
    for organ, (f, what, ev) in ORGANS.items():
        if f is None:
            rows.append((organ, "ACTIVE", what, ev)); continue
        p = tool(f) or tool(Path(f).name)
        rows.append((organ, "ACTIVE" if p else "ABSENT", what, ev if p else "not installed"))
    w = max(len(r[0]) for r in rows)
    print("ZAL OS — organ status (what is really here, not what is described)")
    print("-" * 78)
    for o, st, what, ev in rows:
        mark = "+" if st == "ACTIVE" else "-"
        print(f" {mark} {o.ljust(w)} {st.ljust(7)} {what}")
        print(f"   {' ' * w} {'':7} evidence: {ev}")
    active = sum(1 for r in rows if r[1] == "ACTIVE")
    print("-" * 78)
    print(f"{active}/{len(rows)} organs active on this machine")
    return active, len(rows)

def mission(goal, agents=4):
    mid = uuid.uuid4().hex[:12]
    print(f"\nMISSION {mid}\nGOAL    {goal}\n")
    print("1. acceptance criteria — state them before any work, or there is no way to fail")
    print("   [ ] a real artifact exists    [ ] it was tested    [ ] limits are recorded")
    sim = tool("zalos/zal.py") or tool("zal.py")
    if sim:
        print("\n2. SIMORGH: dispatching agents")
        r = subprocess.run([sys.executable, str(sim), goal, "--agents", str(agents),
                            "--workers", "2", "--db", "/var/lib/zal/anushe.sqlite",
                            "--out", f"/var/lib/zal/mission-{mid}.json"],
                           capture_output=True, text=True, timeout=300)
        try:
            out = json.loads(r.stdout)
            print(f"   status {out['status']}, {out['completed']} agents completed")
            print(f"   recorded in ANUSHE, mission id {out['mission'][:12]}")
        except Exception:
            print("   SIMORGH returned no parseable result:", (r.stderr or r.stdout)[:200])
    else:
        print("\n2. SIMORGH not installed on this machine — mission not dispatched")
    print("\n3. the result above is UNVERIFIED until a test runs against it.")
    print("   Nothing here is a finished product. Say what was built, what was")
    print("   tested, and what is still unknown.")
    return mid

BANNER = r"""
        ZZZZZ   AAA   L         OOO    SSSS
           Z   A   A  L        O   O  S
          Z    AAAAA  L        O   O   SSS
         Z     A   A  L        O   O      S
        ZZZZZ  A   A  LLLLL     OOO   SSSS     Omega-infinity

   ZAL is the creator. MIRAS is the inheritance.
   Nothing here is believed because it is written down.
"""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--mission")
    ap.add_argument("--agents", type=int, default=4)
    a = ap.parse_args()
    os.makedirs("/var/lib/zal", exist_ok=True)
    if a.status: return 0 if status()[0] else 1
    print(BANNER)
    status()
    if a.mission: mission(a.mission, a.agents); return 0
    if not sys.stdin.isatty():
        print("\n(no terminal attached: run with --mission \"goal\")"); return 0
    while True:
        try:
            goal = input("\n  چه چیزی می‌خواهید خلق شود؟  /  What do you want created?\n  > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nstopped."); return 0
        if goal.lower() in ("exit", "quit", "stop"): return 0
        if goal: mission(goal, a.agents)

if __name__ == "__main__": sys.exit(main())
