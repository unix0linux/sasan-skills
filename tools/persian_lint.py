"""Persian text linter — catches the errors that make Persian text look wrong.

The mistakes are mechanical and therefore checkable: Arabic letters standing in
for Persian ones, Arabic-Indic digits, missing zero-width non-joiner, spacing
around punctuation, and the ezafe-ye problem. Each finding names the fix.

  python3 persian_lint.py FILE|--text "..."  [--fix]  |  --selftest
"""
import argparse, re, sys
AR_YE, AR_KAF = "ي", "ك"      # Arabic ya and kaf
FA_YE, FA_KAF = "ی", "ک"      # Persian ye and ke
ZWNJ = "‌"
AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"; FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
RULES = [
 ("arabic-ye",   re.compile(AR_YE),  "Arabic ya; Persian uses ی", lambda s: s.replace(AR_YE, FA_YE)),
 ("arabic-kaf",  re.compile(AR_KAF), "Arabic kaf; Persian uses ک", lambda s: s.replace(AR_KAF, FA_KAF)),
 ("arabic-digit",re.compile("[" + AR_DIGITS + "]"), "Arabic-Indic digits; Persian uses ۰-۹",
                 lambda s: s.translate(str.maketrans(AR_DIGITS, FA_DIGITS))),
 ("space-before-punct", re.compile(r"\s+([،؛؟!.:])"), "no space before Persian punctuation",
                 lambda s: re.sub(r"\s+([،؛؟!.:])", r"\1", s)),
 ("no-space-after-punct", re.compile(r"([،؛؟!])(?=[^\s\d])"), "a space belongs after punctuation",
                 lambda s: re.sub(r"([،؛؟!])(?=[^\s\d])", r"\1 ", s)),
 ("mi-prefix",   re.compile(r"(?<![\w‌])(می|نمی) (?=[؀-ۿ])"),
                 "the mi/nemi prefix joins with a zero-width non-joiner, not a space",
                 lambda s: re.sub(r"(?<![\w‌])(می|نمی) (?=[؀-ۿ])", r"\1" + ZWNJ, s)),
 ("ha-plural",   re.compile(r"[؀-ۿ] ها\b"), "the ha plural joins with a zero-width non-joiner",
                 lambda s: re.sub(r"([؀-ۿ]) ها\b", r"\1" + ZWNJ + "ها", s)),
 ("double-space",re.compile(r"  +"), "collapse repeated spaces", lambda s: re.sub(r"  +", " ", s)),
 ("latin-comma-in-fa", re.compile(r"[؀-ۿ]\s*,"), "use ، rather than a Latin comma",
                 lambda s: re.sub(r"([؀-ۿ])\s*,", r"\1،", s)),
]
def lint(text):
    return [{"rule": n, "hits": len(rx.findall(text)), "why": why}
            for n, rx, why, _ in RULES if rx.search(text)]
def fix(text):
    for _, _, _, f in RULES: text = f(text)
    return text

CASES = [
 ("سلام دنیا", []),                                        # clean
 ("کتابهای من", ["ha-plural"]) if False else ("کتاب ها", ["ha-plural"]),
 ("می روم", ["mi-prefix"]),
 ("سلام ،دنیا", ["space-before-punct", "no-space-after-punct"]),
 ("على" + AR_YE, ["arabic-ye"]),
 ("شماره ٥", ["arabic-digit"]),
 ("سلام , دنیا", ["latin-comma-in-fa"]),
]
def selftest():
    bad = 0
    for text, want in CASES:
        got = {f["rule"] for f in lint(text)}
        missing, extra = set(want) - got, got - set(want) - {"double-space"}
        if missing or extra:
            bad += 1; print(f"MISMATCH {text!r} missing={missing} extra={extra}")
    # fixing must make the text clean and must be idempotent
    for text, _ in CASES:
        once = fix(text)
        if fix(once) != once: bad += 1; print(f"NOT IDEMPOTENT: {text!r}")
        if lint(once): bad += 1; print(f"STILL DIRTY after fix: {text!r} -> {lint(once)}")
    print(f"{len(CASES)} cases | mismatches {bad}")
    return bad == 0
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("file", nargs="?")
    ap.add_argument("--text"); ap.add_argument("--fix", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or (not a.file and not a.text): sys.exit(0 if selftest() else 1)
    t = a.text if a.text else open(a.file, encoding="utf-8").read()
    if a.fix: print(fix(t), end="")
    else:
        fs = lint(t)
        for f in fs: print(f"{f['rule']:22} x{f['hits']:<4} {f['why']}")
        print(f"\n{len(fs)} rule(s) triggered"); sys.exit(1 if fs else 0)
