# Exit codes

Every tool in `tools/` answers in the same three states, because the suite
reads only the exit code and a result channel with fewer states than the
result is the defect class this project has found in itself most often.

| code | means | the suite prints |
|---|---|---|
| `0` | every check that this tool's claim depends on ran, and passed | `PASS` |
| `1` | a check ran and failed | `FAIL` |
| `77` | **nothing was judged**: a precondition was missing | `SKIP` |

77 is the automake convention. `tools/run_all_tests.sh` keys on the code and
nothing else — it used to match the word `SKIP` in the output, and a suite
that genuinely FAILED while printing that word anywhere was counted as
neither a pass nor a failure.

## The line between 77 and 0

This is the part that was inconsistent across four tools until it was
written down here, and the inconsistency produced a false claim in the
council thread, so the rule is mechanical rather than a judgement:

> **77 when the tool judged nothing. 0 when it judged something, named what
> it could not judge, and every judgement it did make passed.**

So:

- `skillcheck` with no PyYAML judges nothing — no frontmatter can be parsed
  at all. **77.**
- `dezhscan` with no openssl judges nothing — it generates the keys it scans.
  **77.**
- `brandcheck` with no Pillow still checks the whole index: every claimed
  mark exists, every skill named is real, nothing on disk is unclaimed. It
  cannot open the pictures, so it says so and **exits 0.**
- `deskwiring` without root still runs 13 of 14 checks and says which one it
  skipped. **0.**

"The tool judged nothing" is not a view about which check matters most. It
is whether the count of checks that ran is zero.

## What a skip must always do

Print what it could not do, in the output, every time — including when the
answer is 0. A run that tested nothing and a run that tested everything must
not be able to print the same line. That is why
`tools/run_all_tests.sh` reports the skipped count unconditionally, even
when it is zero.

## A correction this file exists because of

On 2026-12-07 a council message claimed brandcheck's selftest "exits 77
rather than 0 when a check could not run". It does not and should not: the
`return 77` went into `main()`, not into the selftest's return, and under
the rule above a partial skip is 0 anyway. The claim was found false by
running the tool on a machine without Pillow — not by reading it.

Both halves of that are worth keeping in mind. The code was right and the
sentence about it was wrong, which is the failure mode this repository keeps
producing: a claim written while the intended behaviour is in mind rather
than the actual one.
