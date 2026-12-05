"""ZAL project inventory — separate what is implemented from what is only described.

Step 12 of the ZAL OS specification asks for exactly this before any further
building. A skill with no runnable code is a design document; a skill whose
tool has no tests is untested code. Both are legitimate, but they must not be
counted as the same thing.

  python3 inventory.py [repo-root]
"""
import json, os, re, subprocess, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
# component -> (skill dir or None, tool paths, test paths, evidence marker in docs)
def read(p):
    try: return open(p, encoding="utf-8", errors="replace").read()
    except Exception: return ""

def main():
    skills = sorted(d for d in os.listdir(os.path.join(ROOT, "skills"))
                    if os.path.isdir(os.path.join(ROOT, "skills", d)))
    tools = {}
    for dirpath, _, files in os.walk(os.path.join(ROOT, "tools")):
        for f in files:
            if f.endswith((".py", ".sh")):
                tools[os.path.relpath(os.path.join(dirpath, f), ROOT)] = read(os.path.join(dirpath, f))
    tests = {p: t for p, t in tools.items() if "test" in os.path.basename(p)}
    # count assertions as a weak proxy for how much is actually checked
    assertions = sum(len(re.findall(r"\bassert\w*\(", t)) for t in tests.values())

    rows = []
    for s in skills:
        sk = read(os.path.join(ROOT, "skills", s, "SKILL.md"))
        # a skill is backed if it names a tool path that exists
        named = set(re.findall(r"tools/[\w/.-]+\.(?:py|sh)", sk))
        backing = sorted(n for n in named if n in tools)
        verified = bool(re.search(r"\b\d+\s*/\s*\d+\b.*(?:verified|pass)|PASS\b|verified \d{4}-\d{2}-\d{2}", sk, re.I))
        if backing and verified: state = "IMPLEMENTED+VERIFIED"
        elif backing:            state = "IMPLEMENTED"
        else:                    state = "DESIGN ONLY"
        rows.append((s, state, len(sk), backing))

    w = max(len(r[0]) for r in rows)
    print(f"{'COMPONENT'.ljust(w)} | STATE                | DOC   | BACKED BY")
    print("-" * (w + 60))
    for s, st, n, b in sorted(rows, key=lambda r: (r[1], r[0])):
        print(f"{s.ljust(w)} | {st.ljust(20)} | {str(n//1000)+'k':>5} | {', '.join(os.path.basename(x) for x in b) or '-'}")
    tot = len(rows)
    ver = sum(1 for r in rows if r[1] == "IMPLEMENTED+VERIFIED")
    imp = sum(1 for r in rows if r[1] == "IMPLEMENTED")
    des = sum(1 for r in rows if r[1] == "DESIGN ONLY")
    print(f"\n{tot} components | verified {ver} | implemented {imp} | design only {des}")
    print(f"{len(tools)} tool files, {len(tests)} test files, {assertions} assertions")
    print(f"ratio of design-only components: {des/tot:.0%}")
    # Returning 0 regardless meant an inventory of a repository with zero
    # tools — "ratio of design-only components: 100%" — was a passing suite.
    if tot == 0 or des == tot:
        print("every component is design-only, or there are none at all", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__": sys.exit(main())
