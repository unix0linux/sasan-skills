"""Topic matching with a labelled test set — fixes the false-positive failure.

The original patterns matched 'tle' inside 'title', 'token' inside 'design token'
and 'iso' inside 'ISO 27001'. Bare substrings are the bug. Every pattern here is
word-bounded, and every pattern is checked against labelled negatives that are
known to have fooled the naive version.

  python3 topicmatch.py "some repository description"
  python3 topicmatch.py --selftest
"""
import re, sys

# topic -> list of patterns. \b word boundaries everywhere; multiword phrases preferred
TOPICS = {
 "satellite":   [r"\bsatellites?\b", r"\bTLEs?\b", r"\btwo[- ]line element\b", r"\bSGP4\b",
                 r"\bground stations?\b", r"\borbital\b", r"\bCubeSats?\b"],
 "crypto":      [r"\bcryptocurrenc(y|ies)\b", r"\bblockchains?\b", r"\bsmart contracts?\b",
                 r"\bERC-?\d+\b", r"\bweb3\b", r"\bDeFi\b", r"\bon-?chain\b"],
 "security":    [r"\bantivirus\b", r"\bmalware\b", r"\bYARA\b", r"\bthreat intel\w*\b",
                 r"\bEDR\b", r"\bvulnerabilit(y|ies)\b", r"\bCVE-\d{4}-\d+\b",
                 # 'audit' alone is ambiguous (financial audit), so require the qualifier
                 r"\b(smart contract|security|code|dependency) audit\w*\b"],
 "linux-live":  [r"\blive (cd|usb|iso)\b", r"\blive-build\b", r"\barchiso\b", r"\bdebootstrap\b",
                 r"\bsquashfs\b", r"\bbootable (linux|image|usb)\b"],
 "quantum":     [r"\bquantum comput\w*\b", r"\bqubits?\b", r"\bQiskit\b", r"\bCirq\b",
                 r"\bPennyLane\b", r"\bVQE\b"],
 "materials":   [r"\bDFT\b", r"\bdensity functional\b", r"\bpymatgen\b", r"\bcrystal structures?\b",
                 r"\bphonons?\b", r"\binteratomic potentials?\b"],
 "agents":      [r"\bagent swarms?\b", r"\bmulti-?agent\b", r"\bsubagents?\b",
                 r"\bagent orchestrat\w*\b", r"\bautonomous agents?\b"],
}
# (text, expected topics) -- negatives are the exact strings that broke the old version
CASES = [
 ("TLE parser and SGP4 propagator for cubesat tracking", {"satellite"}),
 ("Set the window title and the page title tag", set()),                 # 'tle' in 'title'
 ("A design token pipeline for our component library", set()),           # 'token'
 ("ISO 27001 compliance checklist generator", set()),                    # 'iso'
 ("Build a bootable Linux live USB with live-build and squashfs", {"linux-live"}),
 ("ERC-20 smart contract auditing toolkit", {"crypto", "security"}),
 ("YARA rules for malware triage, CVE-2024-3094 included", {"security"}),
 ("Qiskit tutorial: VQE on a 4-qubit Hamiltonian", {"quantum"}),
 ("Quantum leap in our product roadmap", set()),                         # marketing 'quantum'
 ("pymatgen workflow computing phonons with DFT", {"materials"}),
 ("Multi-agent orchestration with autonomous agents and subagents", {"agents"}),
 ("A horse-drawn carriage museum catalogue", set()),
 ("Antivirus engine with EDR hooks and threat intelligence feeds", {"security"}),
 ("Ground stations for satellite downlink, orbital mechanics included", {"satellite"}),
 ("Agents of change: our company culture handbook", set()),              # 'agents' alone
]
COMPILED = {t: [re.compile(p, re.I) for p in ps] for t, ps in TOPICS.items()}

def match(text):
    return {t for t, ps in COMPILED.items() if any(p.search(text) for p in ps)}

def selftest():
    fp = fn = 0
    for text, want in CASES:
        got = match(text)
        for extra in got - want:
            print(f"FALSE POSITIVE  [{extra}]  {text!r}"); fp += 1
        for miss in want - got:
            print(f"FALSE NEGATIVE  [{miss}]  {text!r}"); fn += 1
    print(f"{len(CASES)} labelled cases | false positives {fp} | false negatives {fn}")
    return fp == 0 and fn == 0

if __name__ == "__main__":
    if "--selftest" in sys.argv or len(sys.argv) == 1:
        sys.exit(0 if selftest() else 1)
    print(sorted(match(" ".join(sys.argv[1:]))))
