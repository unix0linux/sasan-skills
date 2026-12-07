"""ZAL-CORE — the operator interface and mission router of ZAL OS.

Boots to one question: what do you want created? Turns the answer into a mission
with acceptance criteria, routes it to the organs that exist, and records every
step as an ASHA message in ANUSHE. It never claims an organ it does not have.

  python3 zalcore.py              interactive
  python3 zalcore.py --status     what is really available on this machine
  python3 zalcore.py --mission "goal"   one non-interactive mission
"""
import argparse, json, os, shutil, subprocess, sys, uuid
import sys
from pathlib import Path

# Where missions are recorded. /var/lib/zal in the image, where the desk reads
# the same database; overridable so a mission can run without root anywhere.
STATE = os.environ.get("ZAL_STATE_DIR", "/var/lib/zal")

HERE = Path(__file__).resolve().parent          # tools/zalos/ in the repository
# organ paths below are relative to the tool root: tools/ beside this file in the
# repository, or /opt/zal/tools in the live image where zalcore.py is copied flat.
TOOLS = [HERE.parent, Path("/opt/zal/tools"), HERE / "tools"]
def tool(name):
    for t in TOOLS:
        p = t / name
        if p.exists(): return p
    return None

# organ -> (tool file, what it does, how its evidence is DERIVED)
#
# Nothing here is a written-down number. Every count printed beside an organ is
# either counted out of the test file at the moment of printing, or replaced by
# the command that produces it. An earlier version of this file carried string
# literals ("12/15 endpoints") and claimed to report "what is really here" —
# one of those literals was a figure sasan-world-libraries had already retired,
# and the live tool returned a different one. Numbers that are typed cannot go
# stale quietly, so they are no longer typed.
ORGANS = {
    "AHURA":     (None,                  "core command and routing",                  ("self", None)),
    "ASHA":      ("asha.py",             "agent language and message validation",     ("run", "asha.py --selftest")),
    "SIMORGH":   ("zalos/zal.py",        "multi-agent missions with a track record",  ("tests", "zalos/test_zalos.py:OSTests")),
    "ANUSHE":    ("zalos/ledger.py",     "durable memory and calibrated predictions", ("tests", "zalos/test_zalos.py:LedgerTests")),
    "JAVIDAN":   ("javidan/javidan2.py", "identity, signed backup, recovery test",    ("tests", "javidan/test_javidan2.py")),
    "FARSHGARD": ("bench.py",            "measured evolution, adopt only if proven",  ("tests", "bench/test_bench.py")),
    "DAD":       ("orchestra.py",        "authority, budget and task-graph limits",   ("tests", "autogenesis/test_autogenesis.py")),
    "KAVEH":     ("kaveh.py",            "anatomy of binaries and systems",           ("tests", "kaveh_t/test_kaveh.py")),
    "JAMSHID":   ("liveiso/verify.py",   "image and tool factory",                    ("run", "liveiso/verify.py --mode min")),
    "ARASH":     ("libcheck.py",         "research sources, verified by calling them",("run", "libcheck.py   (needs the network)")),
    "KAYHAN":    ("space_check.py",      "physical and engineering simulation",       ("run", "space_check.py --selftest")),
}

def _count_tests(spec):
    """Count test methods in a test file, now, by loading it. Returns None if
    it cannot be counted — never a guess and never a remembered number."""
    import importlib.util, unittest
    fname, _, cls = spec.partition(":")
    f = tool(fname) or tool(Path(fname).name)
    if f is None:
        return None
    try:
        sys.path.insert(0, str(f.parent))
        sp = importlib.util.spec_from_file_location("_zc_" + f.stem, f)
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        ldr = unittest.TestLoader()
        if cls:
            if not hasattr(m, cls):
                return None
            return len(ldr.getTestCaseNames(getattr(m, cls)))
        return ldr.loadTestsFromModule(m).countTestCases()
    except (Exception, SystemExit):
        # SystemExit too: a test file that exits while being LOADED (to skip
        # on a missing package, say) is uncountable, not a reason for
        # `zalcore --status` -- and everything that imports it -- to die.
        return None
    finally:
        if str(f.parent) in sys.path:
            sys.path.remove(str(f.parent))

def _evidence(kind, arg):
    if kind == "self":
        return "this process"
    if kind == "tests":
        n = _count_tests(arg)
        where = arg.replace(":", " / ")
        return f"{n} tests, counted now in {where}" if n is not None \
               else f"not counted — {where} did not load"
    return f"run it yourself: python3 -I tools/{arg}"

def status():
    rows = []
    for organ, (f, what, spec) in ORGANS.items():
        if f is None:
            rows.append((organ, "ACTIVE", what, _evidence(*spec))); continue
        p = tool(f) or tool(Path(f).name)
        rows.append((organ, "ACTIVE" if p else "ABSENT", what,
                     _evidence(*spec) if p else "not installed"))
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
                            "--workers", "2", "--db", f"{STATE}/anushe.sqlite",
                            "--out", f"{STATE}/mission-{mid}.json"],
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
    # --status only READS. It used to create /var/lib/zal first, so on any
    # machine without root it died with PermissionError before printing a
    # single organ -- and claimcheck, reading no total, reported SKIP. The
    # organ count had not been checked on a laptop since that line was added.
    if a.status: return 0 if status()[0] else 1
    os.makedirs(STATE, exist_ok=True)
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
