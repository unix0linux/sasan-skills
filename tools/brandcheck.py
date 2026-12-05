#!/usr/bin/env python3
"""The logo index must describe the files that are actually on disk.

brand/identities.json maps every identity in the charter to its skill and its
mark. An index like that rots the moment a logo is added or a skill renamed,
and it rots SILENTLY: nothing breaks, the file just starts describing a
repository that no longer exists. Every stale number this project has found
in two weeks worked exactly that way.

So the index is checked rather than trusted:
  * every skill in skills/ appears in the index
  * every logo file on disk is claimed by an identity
  * every logo an identity claims exists
  * an identity with no file says so, instead of pointing at nothing

The last one is the point. A UI that shows a broken image is annoying; an
index that claims a mark exists when it does not is a false claim in a file
whose whole job is to be the truth about marks.

  python3 -I tools/brandcheck.py
  python3 -I tools/brandcheck.py --selftest
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "brand", "identities.json")
LOGOS = os.path.join(ROOT, "brand", "logos")


def check(index_path=INDEX, logos_dir=LOGOS, skills_dir=None):
    skills_dir = skills_dir or os.path.join(ROOT, "skills")
    problems = []
    try:
        idx = json.load(open(index_path, encoding="utf-8"))["identities"]
    except (OSError, ValueError, KeyError) as e:
        return [f"the index itself is unreadable: {type(e).__name__}: {e}"], {}

    on_disk = {f[:-4] for f in os.listdir(logos_dir)} if os.path.isdir(logos_dir) else set()
    claimed, skills_named = set(), set()

    for name, ent in idx.items():
        logo = ent.get("logo")
        if logo:
            claimed.add(os.path.basename(logo)[:-4])
            if not os.path.exists(os.path.join(ROOT, logo)):
                problems.append(f"{name}: claims {logo}, which is not there")
        elif ent.get("status") != "no logo yet":
            problems.append(f"{name}: has no logo and does not say so")
        if ent.get("skill"):
            skills_named.add(ent["skill"])
            if not os.path.isdir(os.path.join(skills_dir, ent["skill"])):
                problems.append(f"{name}: names skill {ent['skill']}, which does not exist")

    for s in sorted(os.listdir(skills_dir)):
        if os.path.isdir(os.path.join(skills_dir, s)) and s not in skills_named:
            problems.append(f"skill {s} is in skills/ and absent from the index")

    for f in sorted(on_disk - claimed):
        problems.append(f"brand/logos/{f}.png is on disk and claimed by nobody")

    return problems, {"identities": len(idx), "logos_on_disk": len(on_disk),
                      "with_logo": len(claimed), "without": len(idx) - len(claimed)}


def selftest() -> int:
    import tempfile, shutil
    ok = []

    def c(n, v):
        ok.append(bool(v)); print(f"  {'PASS' if v else 'FAIL'}  {n}")

    p, s = check()
    c(f"the real index is consistent ({s.get('identities')} identities, "
      f"{s.get('with_logo')} with a mark)", not p)
    if p:
        for x in p[:6]: print(f"        {x}")

    d = tempfile.mkdtemp()
    sk = os.path.join(d, "skills"); os.makedirs(os.path.join(sk, "only-skill"))
    lg = os.path.join(d, "logos"); os.makedirs(lg)
    ix = os.path.join(d, "i.json")

    def write(obj):
        json.dump({"identities": obj}, open(ix, "w", encoding="utf-8"))

    # a claimed file that is not there
    write({"A": {"skill": "only-skill", "logo": "brand/logos/NOPE.png"}})
    pr, _ = check(ix, lg, sk)
    c("a logo that is claimed and missing is caught",
      any("not there" in x for x in pr))

    # a file nobody claims
    open(os.path.join(lg, "ORPHAN.png"), "wb").write(b"\x89PNG")
    write({"A": {"skill": "only-skill", "logo": None, "status": "no logo yet"}})
    pr, _ = check(ix, lg, sk)
    c("a logo file nobody claims is caught",
      any("claimed by nobody" in x for x in pr))

    # a skill missing from the index
    os.makedirs(os.path.join(sk, "forgotten"))
    pr, _ = check(ix, lg, sk)
    c("a skill absent from the index is caught",
      any("absent from the index" in x for x in pr))

    # the control: a consistent small set must produce nothing
    os.remove(os.path.join(lg, "ORPHAN.png"))
    shutil.rmtree(os.path.join(sk, "forgotten"))
    write({"A": {"skill": "only-skill", "logo": None, "status": "no logo yet"}})
    pr, _ = check(ix, lg, sk)
    c(f"a consistent index reports nothing (saw {pr})", not pr)

    # and an unreadable index is a failure, not an empty pass
    open(ix, "w").write("{not json")
    pr, _ = check(ix, lg, sk)
    c("an unreadable index fails rather than passing empty",
      any("unreadable" in x for x in pr))

    print()
    g = sum(ok)
    print(f"{g}/{len(ok)} brand index properties verified")
    return 0 if g == len(ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    problems, stats = check()
    for p in problems:
        print(f"  !! {p}")
    print(f"{stats.get('identities', 0)} identities, "
          f"{stats.get('with_logo', 0)} with a mark, "
          f"{stats.get('without', 0)} still to draw.")
    if problems:
        print("The index does not describe the files on disk.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
