"""ZAL::AWAKEN — audit the 30 Omega-infinity cognitive organs against the skills that actually exist."""
import os, re, glob, json, sys
REPO = sys.argv[1]
# organ -> (duty, regex of concepts that must appear in a covering skill)
ORGANS = {
 "ORIGIN":("create concepts", r"concept|unnamed|vocabulary|notation"),
 "NOESIS":("reasoning", r"decompos|first principle|reasoning"),
 "VOID":("blind spots", r"blind spot|unknown unknown|what you do not know"),
 "AXIOM":("first principles", r"invariant|governing law|assumption"),
 "SOPHIA":("cross-science synthesis", r"interdisciplin|cross.disciplin|across domains|other fields"),
 "CHAOS":("rival hypotheses", r"unconventional|rival|competing option|falsif"),
 "PRISM":("multi-view analysis", r"multi-perspective|comparison|trade|options"),
 "OMNIS":("research", r"source famil|systematic|literature|search"),
 "ABYSS":("less-visible sources", r"deep web|archive|non-indexed|lawful"),
 "NEXUS":("knowledge linking", r"knowledge graph|connect|contradiction"),
 "CHRONOS":("time scenarios", r"half-life|forecast|base rate|scenario"),
 "DREAM":("feasibility ladder", r"feasibilit|gap|binding constraint|verdict"),
 "FORGE":("tool building", r"build.*tool|instrument|input/output contract"),
 "GENESIS":("skills and agents", r"skill|agent|role card"),
 "BIOS":("medical research", r"pubmed|clinicaltrials|biomedical|vaccine"),
 "VITA":("digital life", r"artificial life|digital organism|evolutionary"),
 "COSMIC":("space engineering", r"delta-v|spacecraft|orbit|propulsion"),
 "MATTER":("materials", r"\bDFT\b|material|crystal|phonon|alloy"),
 "ENERGIA":("energy balance", r"energy balance|thermodynamic|efficiency ceiling|kWh|MJ/kg|energy density"),
 "LOGOS":("language & representation", r"notation|grammar|representation|new language"),
 "THEORIA":("theory building", r"theory|falsifiab|predict"),
 "SIMULACRA":("simulation", r"simulat|sensitivity|parameter range"),
 "VERITAS":("validation", r"evidence|provenance|contrary|grade"),
 "REJECTOR":("independent critique", r"red team|reject|pre-mortem|kill"),
 "MNEMOSYNE":("memory", r"memory|provenance|lessons|record"),
 "AEON":("evolution", r"benchmark|regression|version|rollback"),
 "RESILIENCE":("fallback & recovery", r"fallback|recovery path|failure mode|substitute"),
 "ETHOS":("responsibility", r"permission|oversight|ethic|approval|harm"),
 "COSMOS":("coordination & budget", r"budget|orchestrat|coordinat|wave"),
 "REALIZE":("delivery", r"output contract|deliver|artifact"),
}
skills={}
for p in sorted(glob.glob(os.path.join(REPO,"skills/*/SKILL.md"))):
    skills[os.path.basename(os.path.dirname(p))]=open(p,encoding="utf-8").read().lower()
rows=[]
for organ,(duty,pat) in ORGANS.items():
    rx=re.compile(pat,re.I)
    hits=[(n,len(rx.findall(t))) for n,t in skills.items() if rx.search(t)]
    hits.sort(key=lambda x:-x[1])
    strong=[n for n,c in hits if c>=3]
    rows.append((organ,duty,len(hits),strong[:2],"COVERED" if strong else ("WEAK" if hits else "GAP")))
w=max(len(r[0]) for r in rows)
print(f"{'ORGAN'.ljust(w)} | {'DUTY'.ljust(26)} | SKILLS | STATUS   | STRONGEST")
print("-"*100)
for o,d,n,s,st in rows:
    print(f"{o.ljust(w)} | {d.ljust(26)} | {str(n).rjust(6)} | {st.ljust(8)} | {', '.join(s) if s else '-'}")
cov=sum(1 for r in rows if r[4]=="COVERED"); weak=sum(1 for r in rows if r[4]=="WEAK"); gap=sum(1 for r in rows if r[4]=="GAP")
print(f"\n{len(skills)} skills audited. COVERED {cov}/{len(rows)} · WEAK {weak} · GAP {gap}")
if weak or gap:
    print("Needs work:", ", ".join(r[0] for r in rows if r[4] != "COVERED"))
# The runner judges by exit status. Printing "GAP 30" and exiting 0 meant a
# repository with no tools at all was recorded as a passing suite.
import sys
sys.exit(1 if gap else 0)
