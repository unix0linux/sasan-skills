"""Plugin release check — prove the published plugin is what the manifests say it is.

Every rule exists because it actually failed here:
- plugin.json once shipped empty and marketplace.json once sat one directory too deep;
- at 3.1.0 both manifests told every installer "22 expert agent skills" and
  "Seven runnable validators" while the install loaded 26 skills and the test
  suite ran 24 checks. Nothing caught it, because nothing compared the claim
  with the thing.

  python3 plugincheck.py .              static checks (no network, no CLI)
  python3 plugincheck.py . --cli        + `claude plugin validate --strict`
  python3 plugincheck.py . --install    + install from a local marketplace into a
                                          throwaway config dir and compare the
                                          loaded skill list with skills/ on disk
  python3 plugincheck.py --selftest     labelled fixtures, each rule must fire

Exit code is the number of fatal issues (0 = release-ready). Missing `claude`
CLI is reported as SKIP, never as PASS.
"""
import json, os, re, shutil, subprocess, sys, tempfile
try: import yaml
except ImportError: yaml = None

WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty twenty-one twenty-two "
    "twenty-three twenty-four twenty-five twenty-six twenty-seven twenty-eight "
    "twenty-nine thirty".split())}
NUM = r"(\d+|" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")"
SKILL_CLAIM = re.compile(NUM + r"\s+(?:expert\s+)?(?:agent\s+)?skills\b", re.I)
VALIDATOR_CLAIM = re.compile(NUM + r"\s+(?:runnable\s+)?(?:validators|test suites)\b", re.I)

def _n(tok): return int(tok) if tok.isdigit() else WORDS[tok.lower()]

def _version_of_changelog(root):
    p = os.path.join(root, "CHANGELOG.md")
    if not os.path.exists(p): return None
    m = re.search(r"^##\s+v?(\d+\.\d+\.\d+)", open(p, encoding="utf-8").read(), re.M)
    return m.group(1) if m else None

def _skills_on_disk(root):
    d = os.path.join(root, "skills")
    if not os.path.isdir(d): return []
    return sorted(n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n, "SKILL.md")))

def _suite_count(root):
    p = os.path.join(root, "tools", "run_all_tests.sh")
    if not os.path.exists(p): return None
    return len(re.findall(r'^run\s+"', open(p, encoding="utf-8").read(), re.M))

def check(root):
    """Return [(level, message)]; level is fatal or warn."""
    out = []
    def load(rel):
        p = os.path.join(root, ".claude-plugin", rel)
        if not os.path.exists(p): out.append(("fatal", f".claude-plugin/{rel} missing")); return None
        try: d = json.load(open(p, encoding="utf-8"))
        except Exception as e: out.append(("fatal", f"{rel} is not valid JSON: {e}")); return None
        if not isinstance(d, dict) or not d: out.append(("fatal", f"{rel} is empty")); return None
        return d
    plugin, market = load("plugin.json"), load("marketplace.json")
    skills = _skills_on_disk(root)
    if not skills: out.append(("fatal", "no skills/*/SKILL.md found"))
    # frontmatter: the failure that shipped broken skills
    for s in skills:
        raw = open(os.path.join(root, "skills", s, "SKILL.md"), encoding="utf-8").read()
        m = re.match(r"---\n(.*?)\n---\n", raw, re.S)
        if not m: out.append(("fatal", f"skills/{s}: no frontmatter")); continue
        if yaml is None: continue
        try: fm = yaml.safe_load(m.group(1))
        except Exception as e: out.append(("fatal", f"skills/{s}: frontmatter does not parse ({type(e).__name__})")); continue
        if not isinstance(fm, dict) or fm.get("name") != s:
            out.append(("fatal", f"skills/{s}: frontmatter name does not match directory"))
    if yaml is None: out.append(("warn", "PyYAML absent: frontmatter not parsed"))
    if plugin is None or market is None: return out
    # identity and versions
    entries = market.get("plugins") or []
    entry = next((e for e in entries if e.get("name") == plugin.get("name")), None)
    if entry is None: out.append(("fatal", f"marketplace lists no plugin named '{plugin.get('name')}'"))
    versions = {"plugin.json": plugin.get("version"),
                "marketplace metadata": (market.get("metadata") or {}).get("version"),
                "marketplace entry": (entry or {}).get("version"),
                "CHANGELOG": _version_of_changelog(root)}
    seen = {k: v for k, v in versions.items() if v}
    if len(set(seen.values())) > 1:
        out.append(("fatal", "version mismatch: " + ", ".join(f"{k}={v}" for k, v in seen.items())))
    # claims against reality
    suites = _suite_count(root)
    texts = {"plugin.json description": plugin.get("description", ""),
             "marketplace entry description": (entry or {}).get("description", "")}
    rd = os.path.join(root, "README.md")
    if os.path.exists(rd): texts["README.md"] = open(rd, encoding="utf-8").read()
    for where, t in texts.items():
        for m in SKILL_CLAIM.finditer(t):
            if _n(m.group(1)) != len(skills):
                out.append(("fatal", f"{where} claims '{m.group(0)}' but {len(skills)} skills are on disk"))
        for m in VALIDATOR_CLAIM.finditer(t):
            if suites is not None and _n(m.group(1)) != suites:
                out.append(("fatal", f"{where} claims '{m.group(0)}' but run_all_tests.sh runs {suites}"))
    # what the publish guide asks for (code.claude.com/docs/en/plugins/publish)
    if not os.path.exists(rd): out.append(("warn", "no README.md at plugin root"))
    for k in ("homepage", "repository"):
        v = plugin.get(k)
        if not v: out.append(("warn", f"plugin.json has no '{k}'"))
        elif not re.match(r"https?://", v if isinstance(v, str) else ""):
            out.append(("fatal", f"plugin.json '{k}' must be a URL"))
    return out

def _run(cmd, env=None, timeout=180):
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    return p.returncode, p.stdout + p.stderr

def cli_validate(root):
    if not shutil.which("claude"): return "SKIP", "claude CLI not installed"
    rc, out = _run(["claude", "plugin", "validate", "--strict", root])
    return ("PASS" if rc == 0 else "FAIL"), out.strip().splitlines()[-1] if out.strip() else f"exit {rc}"

def install_check(root):
    """Install from a local marketplace into a throwaway config dir, compare skills."""
    if not shutil.which("claude"): return "SKIP", "claude CLI not installed"
    plugin = json.load(open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8"))
    market = json.load(open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8"))
    pid = f"{plugin['name']}@{market['name']}"
    cfg = tempfile.mkdtemp(prefix="plugincheck-")
    env = dict(os.environ, CLAUDE_CONFIG_DIR=cfg)
    try:
        for cmd in (["claude", "plugin", "marketplace", "add", os.path.abspath(root)],
                    ["claude", "plugin", "install", pid]):
            rc, out = _run(cmd, env)
            if rc: return "FAIL", f"{' '.join(cmd[1:4])} exit {rc}: {out.strip()[-200:]}"
        rc, out = _run(["claude", "plugin", "details", pid], env)
        if rc: return "FAIL", f"details exit {rc}"
        m = re.search(r"Skills \((\d+)\)\s+(.*)", out)
        if not m: return "FAIL", "details printed no skill inventory"
        loaded = sorted(x.strip() for x in m.group(2).split(","))
        disk = _skills_on_disk(root)
        if loaded != disk:
            return "FAIL", f"loaded {len(loaded)} skills, disk has {len(disk)}; " \
                           f"missing {sorted(set(disk)-set(loaded))}, extra {sorted(set(loaded)-set(disk))}"
        tok = re.search(r"Always-on:\s+~?([\d,]+)", out)
        return "PASS", f"{pid} installed, {len(loaded)}/{len(disk)} skills loaded" + \
                       (f", always-on ~{tok.group(1)} tokens" if tok else "")
    finally:
        shutil.rmtree(cfg, ignore_errors=True)

# ---------------------------------------------------------------- self test
def _fixture(d, *, skills=("alpha", "beta"), desc="Two expert skills.", pv="1.0.0", mv="1.0.0",
             cl="1.0.0", bad_yaml=False, homepage="https://example.org", readme="Two skills.\n"):
    os.makedirs(os.path.join(d, ".claude-plugin"))
    for s in skills:
        os.makedirs(os.path.join(d, "skills", s))
        dsc = 'desc: with: colon' if bad_yaml and s == skills[0] else '"ok"'
        open(os.path.join(d, "skills", s, "SKILL.md"), "w").write(f"---\nname: {s}\ndescription: {dsc}\n---\nbody\n")
    p = {"name": "fx", "version": pv, "description": desc, "homepage": homepage, "repository": homepage}
    json.dump(p, open(os.path.join(d, ".claude-plugin", "plugin.json"), "w"))
    json.dump({"name": "fxm", "owner": {"name": "t"}, "metadata": {"version": mv},
               "plugins": [{"name": "fx", "source": "./", "version": mv, "description": desc}]},
              open(os.path.join(d, ".claude-plugin", "marketplace.json"), "w"))
    open(os.path.join(d, "CHANGELOG.md"), "w").write(f"# Changelog\n\n## {cl} (x)\n")
    if readme is not None: open(os.path.join(d, "README.md"), "w").write(readme)
    os.makedirs(os.path.join(d, "tools"))
    open(os.path.join(d, "tools", "run_all_tests.sh"), "w").write('run "a" x\nrun "b" y\n')

def selftest():
    cases = [  # (label, fixture kwargs, substring a fatal must contain, or None = no fatal)
        ("clean release", {}, None),
        ("the 3.1.0 defect: stale skill count", {"desc": "22 expert agent skills."}, "claims '22 expert agent skills'"),
        ("word-number skill count", {"desc": "Three skills."}, "claims 'Three skills'"),
        ("stale validator count", {"desc": "Seven runnable validators back it."}, "run_all_tests.sh runs 2"),
        ("README claim checked too", {"readme": "Five skills here.\n"}, "README.md claims"),
        ("plugin vs marketplace version", {"mv": "1.1.0"}, "version mismatch"),
        ("CHANGELOG not bumped", {"cl": "0.9.0"}, "version mismatch"),
        ("frontmatter ': ' breaks YAML", {"bad_yaml": True}, "does not parse"),
        ("homepage not a URL", {"homepage": "example.org"}, "must be a URL"),
        ("correct count passes", {"desc": "2 skills, 2 validators."}, None),
    ]
    if yaml is None: cases = [c for c in cases if c[0] != "frontmatter ': ' breaks YAML"]
    ok = 0
    for label, kw, want in cases:
        d = tempfile.mkdtemp()
        try:
            shutil.rmtree(d); os.makedirs(d); _fixture(d, **kw)
            fatals = [m for lvl, m in check(d) if lvl == "fatal"]
            good = (not fatals) if want is None else any(want in f for f in fatals)
        finally: shutil.rmtree(d, ignore_errors=True)
        print(f"{'PASS' if good else 'FAIL'}  {label}" + ("" if good else f"  -> {fatals}"))
        ok += good
    # missing manifest must be fatal, not a crash
    d = tempfile.mkdtemp()
    try:
        _fixture(os.path.join(d, "r")); os.remove(os.path.join(d, "r", ".claude-plugin", "plugin.json"))
        good = any("plugin.json missing" in m for _, m in check(os.path.join(d, "r")))
    finally: shutil.rmtree(d, ignore_errors=True)
    print(f"{'PASS' if good else 'FAIL'}  missing plugin.json is fatal"); ok += good
    total = len(cases) + 1
    print(f"\n{ok}/{total} passed"); return ok == total

if __name__ == "__main__":
    a = sys.argv[1:]
    if "--selftest" in a: sys.exit(0 if selftest() else 1)
    root = next((x for x in a if not x.startswith("--")), ".")
    issues = check(root)
    fatal = sum(1 for lvl, _ in issues if lvl == "fatal")
    for lvl, m in issues: print(f"{lvl.upper():5}  {m}")
    if "--cli" in a or "--install" in a:
        st, msg = cli_validate(root); print(f"{st:5}  claude plugin validate --strict: {msg}"); fatal += st == "FAIL"
    if "--install" in a:
        st, msg = install_check(root); print(f"{st:5}  local install: {msg}"); fatal += st == "FAIL"
    print(f"\n{len(_skills_on_disk(root))} skills on disk, {fatal} fatal, "
          f"{sum(1 for l, _ in issues if l == 'warn')} warnings")
    sys.exit(min(fatal, 99))
