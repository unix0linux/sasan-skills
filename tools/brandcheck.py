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


# A logo that was cut through
# -----------------------------------------------------------------------
# Everything above reads the INDEX. The index can be perfectly consistent
# while the pictures are wrong, and twice now they have been: the first pass
# of the cutting script clipped three captions, and a review found five more
# carrying the next row of the contact sheet along the bottom edge. Neither
# was visible in a file listing and neither was caught by anything here --
# both were caught by a person building a contact sheet and looking.
#
# This is the weak check that can be automated: a crop that was made at the
# right place ends in a dark margin, and a crop made through something ends
# in ink at the very edge. Every one of the 13 crops known to be right has a
# margin of at least 22 pixels on every side.
#
# IT HAS TWO LIMITS, both found by running it:
#
#   1. It does NOT catch residue that sits ABOVE the edge. Trimming eight
#      pixels off a bad crop makes this check pass while leaving the next
#      row's orbit plainly visible.
#   2. It cannot tell a crop made THROUGH something from one merely made
#      TIGHT against it. It flagged a mark whose caption was complete and
#      legible with two pixels to spare, which was a real inconsistency
#      worth fixing but not the defect the message named.
#
# So it reports what it measures -- ink at the edge -- and says no more than
# that. It is a guard against the crop moving, not a substitute for looking
# at the sheet.
EDGE_MARGIN = 8


def _pixel_problems(logos_dir):
    try:
        from PIL import Image
    except ImportError:
        # This used to `return []` under a comment saying it was "reported as
        # skipped by the caller's stats, not passed". It was not: an empty
        # problem list IS a pass, and the comment described an intention
        # rather than the code. A run on another machine then found that CI
        # never installed Pillow at all, so the pixel check added for the
        # logo crops had never once run in an automated build -- it passed
        # silently every time.
        #
        # None, not []. The caller must be able to tell "I looked and found
        # nothing" from "I could not look", because brandcheck's claim is
        # that the marks are right and it cannot make that claim unseen.
        return None
    out = []
    if not os.path.isdir(logos_dir):
        return out
    for f in sorted(os.listdir(logos_dir)):
        if not f.endswith(".png"):
            continue
        path = os.path.join(logos_dir, f)
        try:
            g = Image.open(path).convert("L")
        except OSError as e:
            out.append(f"brand/logos/{f}: unreadable ({type(e).__name__})")
            continue
        w, h = g.size
        px = g.load()
        rows = [sum(1 for x in range(0, w, 2) if px[x, y] > 90) > w // 80
                for y in range(h)]
        cols = [sum(1 for y in range(0, h, 2) if px[x, y] > 90) > h // 80
                for x in range(w)]
        top = next((i for i, v in enumerate(rows) if v), h)
        bottom = next((i for i, v in enumerate(reversed(rows)) if v), h)
        left = next((i for i, v in enumerate(cols) if v), w)
        right = next((i for i, v in enumerate(reversed(cols)) if v), w)
        tight = [n for n, v in (("top", top), ("bottom", bottom),
                                ("left", left), ("right", right))
                 if v < EDGE_MARGIN]
        if tight:
            out.append(f"brand/logos/{f}: ink reaches the {', '.join(tight)} "
                       f"edge (margins t{top} b{bottom} l{left} r{right}; "
                       f"the other marks carry at least 22). Look at it: "
                       f"this is either a crop through the next row or one "
                       f"cut tight, and only a person can tell which.")
    return out


def check(index_path=INDEX, logos_dir=LOGOS, skills_dir=None):
    skills_dir = skills_dir or os.path.join(ROOT, "skills")
    problems = []
    try:
        idx = json.load(open(index_path, encoding="utf-8"))["identities"]
    except (OSError, ValueError, KeyError) as e:
        return [f"the index itself is unreadable: {type(e).__name__}: {e}"], {}

    on_disk = {f[:-4] for f in os.listdir(logos_dir)} if os.path.isdir(logos_dir) else set()
    claimed, skills_named = set(), set()
    unlooked = []   # checks that could not run: never silently a pass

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

    pixel = _pixel_problems(logos_dir)
    if pixel is None:
        unlooked.append("the marks themselves were not opened: Pillow is not "
                        "installed, so no crop was checked")
    else:
        problems.extend(pixel)

    return problems, {"identities": len(idx), "logos_on_disk": len(on_disk),
                      "with_logo": len(claimed), "without": len(idx) - len(claimed),
                      "unlooked": unlooked}


def selftest() -> int:
    import tempfile, shutil
    ok = []
    skipped = []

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
    # The pixel check, proved able to fail. A check on pictures that has
    # never rejected a picture is not known to look at them at all -- which
    # is exactly what the index checks above were doing while five marks
    # carried the next row of the sheet along their bottom edge.
    try:
        from PIL import Image
        import tempfile
        d = tempfile.mkdtemp()

        def mark(name, h, ink_to_edge):
            im = Image.new("RGB", (200, h), (0, 0, 0))
            for y in range(40, h - (2 if ink_to_edge else 40)):
                for x in range(30, 170):
                    if (x + y) % 7 == 0:
                        im.putpixel((x, y), (220, 190, 140))
            im.save(os.path.join(d, f"{name}.png"))

        mark("clean", 300, False)
        c("a mark with a proper margin is not flagged",
          not _pixel_problems(d))
        mark("severed", 300, True)
        probs = _pixel_problems(d)
        c("a mark whose ink reaches the bottom edge IS flagged",
          any("severed" in x and "bottom" in x for x in probs))
        c("and the message gives the measurement, not just a verdict",
          any("margins t" in x for x in probs))
        c("while the clean one beside it is still not flagged",
          not any("clean.png" in x for x in probs))
        # The limit, asserted so nobody reads more into a pass than is there.
        mark("tight", 300, False)
        im = Image.open(os.path.join(d, "tight.png"))
        im.crop((0, 0, 200, 272)).save(os.path.join(d, "tight.png"))
        c("but a crop trimmed just clear of the edge passes, which is this "
          "check's known blind spot",
          not any("tight.png" in x for x in _pixel_problems(d)))
    except ImportError:
        # Not a pass and not a failure. An independent review on a machine
        # without Pillow got brandcheck's own selftest reporting 7/8 -- the
        # main run skipped correctly, and then the selftest of the same tool
        # counted the unrun check as a failed property. A missing dependency
        # is a precondition, not a defect, and these two answers were on
        # opposite sides of that line in one file.
        print("  SKIP  the pixel checks need Pillow")
        skipped.append("the pixel checks need Pillow")

    # The could-not-look path, asserted where Pillow IS present -- the branch
    # no test could reach was the branch that was wrong. It returned an empty
    # problem list, which reads as a clean pass, under a comment claiming it
    # was reported as a skip.
    import builtins
    _imp = builtins.__import__

    def _no_pil(name, *a, **k):
        if name == "PIL" or name.startswith("PIL."):
            raise ImportError("blocked for this check")
        return _imp(name, *a, **k)

    builtins.__import__ = _no_pil
    try:
        blind = _pixel_problems(LOGOS)
        # Inside the block. This used to call check() AFTER Pillow was
        # restored and assert unlooked == []: with Pillow installed it
        # measured nothing, and without Pillow it failed the very behaviour
        # it was written to protect -- the right answer, called a FAIL.
        blind_stats = check()[1]
    finally:
        builtins.__import__ = _imp
    c("without Pillow the pixel check says it could not look, rather than "
      f"returning a clean pass (saw {blind!r})", blind is None)
    c("and the caller turns that into a skip, not a pass "
      f"(unlooked: {blind_stats.get('unlooked')})", bool(blind_stats.get("unlooked")))

    g = sum(1 for x in ok if x)
    tail = f", {len(skipped)} skipped" if skipped else ""
    print(f"{g}/{len(ok)} brand index properties verified{tail}")
    for sk in skipped:
        print(f"  not run: {sk}")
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
        return 1
    # An unrun check is always NAMED. The exit code is 0, not 77: without
    # Pillow this tool still checked the whole index -- every claimed mark
    # exists, every skill named is real, nothing on disk is unclaimed -- and
    # 77 means nothing was judged. See docs/EXIT-CODES.md, which exists
    # because this line said 77 while deskwiring said 0 for the same shape,
    # and a council message then claimed a behaviour that was in neither.
    for u in stats.get("unlooked", []):
        print(f"  SKIP: {u}")
    if stats.get("unlooked"):
        print("The index is consistent, but the pictures were not opened. "
              "That is not the same claim, so it is printed rather than "
              "folded into the line above.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
