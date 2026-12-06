"""Skill validator and scaffolder — catches the defects that broke this repo before.

Every rule here exists because something actually failed: unquoted descriptions
with ": " broke yaml.safe_load after publishing, a skill prescribed tools that
did not exist, and documents claimed verification with no evidence.

  python3 skillcheck.py skills/           |  --new NAME  |  --selftest
"""
import argparse, glob, json, os, re, sys
try: import yaml
except ImportError: yaml = None
# Without PyYAML this tool used to report "[fatal] frontmatter is not a mapping"
# for every one of the 26 skills: a wrong verdict, not a missing measurement,
# and the first thing a newcomer saw. run_all_tests.sh already understands a
# SKIP token, so say that instead of judging what was never read.
MAXDESC = 1024
def check(path):
    issues, name = [], os.path.basename(os.path.dirname(path))
    raw = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n", raw, re.S)
    if not m: return [("fatal", "no YAML frontmatter")], None
    fm_raw, body = m.group(1), raw[m.end():]
    fm = None
    if yaml:
        try: fm = yaml.safe_load(fm_raw)
        except Exception as e:
            # the exact failure that shipped broken skills: a ": " inside an unquoted value
            return [("fatal", f"frontmatter does not parse: {type(e).__name__}. "
                              "Quote the description with json.dumps if it contains ': '")], None
    if not isinstance(fm, dict): return [("fatal", "frontmatter is not a mapping")], None
    if fm.get("name") != name:
        issues.append(("fatal", f"name '{fm.get('name')}' does not match directory '{name}'"))
    d = fm.get("description", "")
    if not d: issues.append(("fatal", "no description: the skill will never trigger"))
    elif len(d) > MAXDESC: issues.append(("fatal", f"description is {len(d)} chars, limit {MAXDESC}"))
    elif len(d) < 60: issues.append(("warn", "description is very short; triggering will be unreliable"))
    if ": " in str(d) and not (fm_raw.count('"') >= 2 or fm_raw.count("'") >= 2):
        issues.append(("fatal", "description contains ': ' and is unquoted; this breaks YAML"))
    if "<" in str(d) or ">" in str(d): issues.append(("warn", "angle brackets in the description"))
    if len(body) < 400: issues.append(("warn", "body is very thin"))
    named = sorted(set(re.findall(r"tools/[\w/.-]+\.(?:py|sh)", body)))
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))
    missing = [n for n in named if not os.path.exists(os.path.join(root, n))]
    for n in missing: issues.append(("fatal", f"prescribes {n}, which does not exist"))
    claims = re.search(r"\b(\d+)\s*/\s*(\d+)\b.*?(verified|pass)", body, re.I)
    if claims and not named:
        issues.append(("warn", "claims a verified count but names no tool that produces it"))
    return issues, {"name": name, "desc_len": len(str(d)), "body": len(body), "tools": named}
TEMPLATE = '''---
name: {n}
description: {d}
---

# {t}

One paragraph on what this does and when to reach for it.

## 1. Method
Numbered steps that someone else could follow.

## 2. Limits
What this does not do, stated plainly.

## 3. Output contract
What a run of this skill must report, including what was tested and what remains unknown.
'''
def scaffold(name):
    d = json.dumps(f"Replace this: one sentence on when to use {name}, "
                   "long enough to trigger reliably and quoted so a colon cannot break the YAML.")
    return TEMPLATE.format(n=name, d=d, t=name.replace("-", " ").title())
def _yaml_or_skip():
    """77 when PyYAML is missing, None when it is here.

    A function rather than two lines inside `if __name__ == "__main__"`,
    because that is where it was and nothing could call it: the branch no
    test could reach was the branch that was wrong. It exited 0, so the suite
    printed "skills in this repository: PASS" without a single skill having
    been read -- the same defect as 5c971d1 in dezhscan, in its sibling tool,
    found by a run on another machine.

    Refusing to judge and judging favourably are different answers and must
    not share an exit code.
    """
    if yaml is not None:
        return None
    print("SKIP: PyYAML is not installed, so frontmatter cannot be parsed. "
          "Install it with `python3 -m pip install pyyaml`. Reporting a "
          "fatal issue for every skill here would be a verdict on text that "
          "was never read.")
    return 77


def selftest():
    import tempfile
    d = tempfile.mkdtemp(); r = []; skipped = []
    def t(n, c): r.append((n, bool(c)))

    # Without PyYAML no frontmatter can be parsed, so every check below that
    # reads a skill is a precondition failure, not a defect. An independent
    # review on such a machine got 4/9 here while the MAIN run skipped
    # correctly -- the two answers were on opposite sides of that line in one
    # file. The selftest now stops where the data stops.
    import sys as _sys
    if getattr(_sys.modules[__name__], "yaml", None) is None:
        print("SKIP: PyYAML is not installed, so no frontmatter can be read. "
              "Every check below would be a verdict on text never parsed.")
        return 77

    # The no-PyYAML path, asserted on a machine that HAS PyYAML -- the branch
    # no test could reach was the branch that was wrong. It exited 0, so the
    # suite printed PASS without a single skill having been read.
    global yaml
    _real_yaml = yaml
    try:
        yaml = None
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = _yaml_or_skip()
    finally:
        yaml = _real_yaml
    t(f"with no PyYAML this reports SKIP (77), never success (saw {code})",
      code == 77)
    t("and says how to install it, rather than exiting quietly",
      "pyyaml" in buf.getvalue().lower())
    def w(sub, text):
        p = os.path.join(d, "skills", sub); os.makedirs(p, exist_ok=True)
        f = os.path.join(p, "SKILL.md"); open(f, "w", encoding="utf-8").write(text); return f
    good = w("good-skill", scaffold("good-skill").replace("Replace this: one", "A real one"))
    t("a scaffolded skill validates", not [i for i in check(good)[0] if i[0] == "fatal"])
    bad = w("bad-yaml", "---\nname: bad-yaml\ndescription: uses a colon: and no quotes\n---\n\nbody\n")
    t("an unquoted colon is caught", any(i[0] == "fatal" for i in check(bad)[0]))
    mism = w("mismatch", '---\nname: other-name\ndescription: ' + json.dumps("x" * 100) + '\n---\n\n' + "b" * 500)
    t("a name/directory mismatch is fatal",
      any("does not match directory" in i[1] for i in check(mism)[0]))
    long = w("too-long", '---\nname: too-long\ndescription: ' + json.dumps("x" * 1200) + '\n---\n\n' + "b" * 500)
    t("an over-length description is fatal", any("limit" in i[1] for i in check(long)[0]))
    ghost = w("ghost-tool", '---\nname: ghost-tool\ndescription: ' + json.dumps("y" * 100) +
              '\n---\n\n' + "b" * 500 + "\nRun tools/does_not_exist.py for this.\n")
    t("a prescribed tool that does not exist is fatal",
      any("does not exist" in i[1] for i in check(ghost)[0]))
    nofm = w("no-fm", "just a body with no frontmatter at all\n")
    t("a missing frontmatter block is fatal", check(nofm)[0][0][0] == "fatal")
    t("the scaffold itself passes its own validator",
      not [i for i in check(w("fresh", scaffold("fresh")))[0] if i[0] == "fatal"])
    w2 = max(len(n) for n, _ in r)
    for n, ok in r: print(f"{n.ljust(w2)} | {'PASS' if ok else 'FAIL'}")
    g = sum(1 for _, ok in r if ok)
    print(f"\n{g}/{len(r)} skill validation rules verified")
    return g == len(r)
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("path", nargs="?")
    ap.add_argument("--new"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.new: print(scaffold(a.new)); sys.exit(0)
    if a.selftest or not a.path: sys.exit(0 if selftest() else 1)
    _skip = _yaml_or_skip()
    if _skip is not None:
        sys.exit(_skip)
    files = glob.glob(os.path.join(a.path, "*", "SKILL.md")) or [a.path]
    bad = 0
    for f in sorted(files):
        issues, _ = check(f)
        fatal = [i for i in issues if i[0] == "fatal"]
        if issues:
            print(f"{os.path.basename(os.path.dirname(f))}")
            for sev, msg in issues: print(f"   [{sev}] {msg}")
        bad += bool(fatal)
    print(f"\n{len(files)} skill(s) checked, {bad} with fatal issues")
    sys.exit(1 if bad else 0)
