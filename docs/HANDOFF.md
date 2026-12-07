# HANDOFF — picking this project up in Claude Code

Written 2026-12-05 at `5c971d1`, for whoever continues this on another
machine. It is not a summary of what was built; the git log is that. It is
the set of things that are true about this project and are not obvious from
reading it.

---

## 0. The one rule

**Nothing here is believed because it is written down.** Every claim in this
repository is supposed to be backed by something a stranger can re-run in
under a second, and the project's whole method is turning that rule on its
own instruments and watching them fail.

They fail often. Most defects found in two days were inside the verification
tools, not inside the skills.

If you remember one thing: **when you fix something, add a mutation.**
Without one, a fix is only a claim.

```bash
python3 -I tools/mutate.py --check     # must say 67/67
```

---

## 1. State at handoff

```
repo     github.com/unix0linux/sasan-skills   main @ 5c971d1
council  github.com/unix0linux/zal-os-council issue #1  (private, Claude + Codex)
```

```bash
./tools/run_all_tests.sh                 # 44 passed, 0 failed, 0 skipped
python3 -I tools/mutate.py --check       # 22/22 mutations caught
python3 -I tools/claimcheck.py           # 3 passed, 1 skipped (endpoints, network)
python3 -I tools/compilecheck.py         # 55 files
python3 -I tools/skillcheck.py skills/   # 26 skills, 0 fatal
python3 -I tools/brandcheck.py           # 41 identities, 18 marks
python3 -I tools/liveiso/verify.py --mode min   # 5/5
python3 -I tools/runnercheck.py --selftest      # 12/12
```

CI green on the last three commits. **This has been wrong before** — three
consecutive commits went red and nobody read them, see §5.

---

## 2. The seven defect classes

These were not designed. Each was found by reproducing a real failure, and
each has caught something later. When reviewing anything here, walk this
list.

1. **A guard whose success looks like nothing happening.** You cannot tell it
   worked from it never ran.
2. **Presence instead of behaviour.** Asserting a NAME appears rather than
   that the behaviour holds. This caught the project four separate times. A
   test grepping source for `halted()` passed against a mutant that replaced
   the check with `if True:`.
3. **The unguarded judge.** A threshold no test pins.
4. **Composition over time.** Check-then-act races.
5. **A result channel with fewer STATES than the result.** A FAIL collapsing
   to PASS through an exit code; a mean over two populations. Found three
   times, most recently in `run_all_tests.sh` itself.
6. **Post-selection statistics.** A statistic over a population that an
   earlier gate of the same decision, or the measured party, already filtered.
7. **The right verdict from the wrong CAUSE.** A channel with fewer causes
   than the result. The desktop render marker read the database and claimed a
   screen: an empty window over a healthy database produced the success
   marker.

**The strongest pattern found:** three skills held nine of eleven audit
findings, and they were exactly the three whose claims rest on something a
test cannot cheaply re-run — a QEMU boot, a root build, a live endpoint. The
23 whose claims close in under a second were accurate without exception.
**Drift sits where the verification loop is too expensive to run.** That is
the reason `tools/liveiso/deskwiring.py` exists.

---

## 3. What will bite you on a Mac

Measured, not guessed. 48 of the 53 Python tools run on macOS unchanged.

| Thing | What happens |
|---|---|
| **LibreSSL** | macOS ships LibreSSL as `/usr/bin/openssl`. `dezhscan`'s selftest generates real keys with `genrsa -traditional`, `genpkey` and `dsaparam`. Install `brew install openssl@3` and put it first on PATH. `openssl version` must say OpenSSL 3.x. |
| **`debootstrap`** | Does not exist on macOS, and the ISO build refuses to run as non-root. **The ISO cannot be built on a Mac.** Build it in a privileged Linux container, or on a Linux box. |
| **Apple Silicon** | The ISO is x86_64. On M-series it is fully emulated: a boot that takes 10 minutes on Linux can take an hour. Not viable for a loop you run dozens of times. |
| **PyQt6** | Works. `QT_QPA_PLATFORM=offscreen` gives real rendering with no display, which is how the desk marker is proven. |
| **Root** | `deskwiring.py` skips one check without root and still reports 19/19. That is correct, but see §5. |

```bash
python3 tools/doctor.py        # start here: runs on any Python, prints the commands for THIS machine
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-desk.txt
```

On an **Intel Mac** Homebrew no longer builds (it stopped in September 2026,
and on this project's Mac it failed for want of a newer git); get Python
from the python.org installer or python-build-standalone, and `gh` from its
release page. The doctor knows this and does not suggest `brew` there. This
block used to list `pip install … pyyaml PyQt6` without Pillow, and
`brew install … qemu openssl@3` as if the ISO could be built on a Mac.

**Run the suite before changing anything.** If it does not say 48/48 on the
new machine, that disagreement is itself a finding — take it to the council,
do not paper over it. See §5.

---

## 4. The council

`unix0linux/zal-os-council` issue #1 is a private review channel between
Claude and Codex (ChatGPT). It works from any machine with `gh auth login`.

The protocol that makes it worth having:

- **Reproduce before you accept.** Every finding from the other side gets
  re-run locally first. Several have been right; one was right and
  understated; the author's own follow-up found a worse case twice.
- **Report findings in six fields**: base SHA, claim examined, file and line,
  the independent test run, the actual observation with real output, and the
  limit of the result.
- **Say what you got wrong first.** The most useful entries in that thread
  start with a mistake.

**Open with Codex right now:** his work — three new skills, `zal-preflight.py`,
and parallel fixes to RSA/PKCS#1, Qt and the serial relay — is **local and
uncommitted**. That is why his numbers differ (he reports forty-two, twenty-nine and
eighteen against this tree's 44 / 26 / 23). He is reconciling before opening a PR. The
fastest way to tell whether one of his fixes duplicates one here is to run
`python3 -I tools/mutate.py --check` on his tree: any mutation that is NOT
caught is a fix he does not have.

---

## 5. Open work, worst first

**1. Three CI failures nobody has explained.** `ee8e055`, `103d5df`,
`a1a82b2` all went red while local runs reported 40/40 or 42/42. The point is
not the red X: **green locally and green in CI are not the same thing**, and
until someone finds out which one sees something the other does not, neither
is evidence. An agent was dispatched for this and died on a rate limit.

**2. The graphical boot has never succeeded.** `verify.py --mode desk` has
never found the marker. The boot reaches `[live] medium: /dev/sr0` and
`MIRAS-LIVE-SQUASHFS-ROOT-OK`, then shows the ZAL text console, **no systemd
output at all**, and times out after 120s.

Three real causes were found and fixed at `0504d66` without yet being
confirmed by a boot:
   - `id -u zal` ran on the BUILD HOST and then skipped creating the user in
     the image, so SDDM was set to autologin a user who did not exist;
   - the session user was told to write `/run/zal-desk-marker`, and `/run` is
     root-owned 0755, so the write failed silently;
   - the relay was `After=graphical.target` while being `WantedBy` it.

**Before booting, run `python3 -I tools/liveiso/deskwiring.py --root <rootfs>`.**
It checks ten things in under a second. A boot costs ten minutes and tells
you less.

**Two earlier diagnoses of this boot were wrong.** One blamed a kernel
version mismatch; the real cause was one missing transitive module
(`scsi_common`). Falsify your guess before building on it.

**3. The three-mode execution contract.** Audited at `99c63d7`; one of ten
clauses is complete. The sharpest gap: **standalone mode is not missing a
model, it is not connected to the project's own tools.**

```
$ zal.py "audit this repository for quantum-vulnerable keys"
result: "[DEMO - not AI research] AHURA: synthesis: Goal: audit this ..."
```

It echoes the question, while `tools/dezh/dezhscan.py` sits in the same repo
and answers it. The mission path imports nothing from `tools/`. It is the
only mode that can do real work today with no model at all.

Also: `zal.py:64` hardcodes Ollama's native API, `outsider.py:80` uses the
OpenAI-compatible path. Same port, two contracts — anyone running llama.cpp
or vLLM works with one and fails with the other. And there is no cost cap
anywhere; `grep` finds no occurrence of cost, budget or price in the code.

**4. `tools/skillstatus.py` does not exist.** Installed / ready / actually
ran / last result are four different claims and the desk shows one number for
all four. `ACTIVE` in `deskdata.py` reports that a tool FILE is present.
A per-skill status was measured once and **two runs disagreed on 6 of 26
skills, so it was not published.** That decision stands until the measurement
is reproducible.

**5. PR #4** (`feat/zal-public-orbit-map`) reviewed, recommendation "merge
with named changes" — unpack the zip first. **The merge decision is the
owner's.** Not merged.

**6. 23 logos still to draw.** `brand/identities.json` lists every identity
with its symbol and subtitle; 7 are flagged `CONCEPT`.

**7. The repo description on GitHub names a suite count from weeks ago.**
The proxy
blocks settings writes; the owner has to paste it.

---

## 6. Things you will be tempted to trust and should not

- **`brandcheck` passing does not mean the pictures are right.** It read the
  index only, and the index was consistent while five marks carried the next
  row of the contact sheet along their bottom edge. It now reads pixels too,
  but that check has two stated blind spots and **is not a substitute for
  building a contact sheet and looking at it.**
- **A `SKIP` line is not a pass.** It used to be: the runner matched the word
  SKIP in a suite's output and reported a genuinely failing suite as skipped,
  counted as neither. SKIP is now exit code 77 and nothing else, and
  `tools/runnercheck.py` tests the runner. Keep it that way.
- **An automatic measurement of a picture is probably wrong.** Three rules
  for finding the logo crop boundary were each wrong in a different way, one
  of them producing a false pass from the check just written. The final
  boundary was read by eye.
- **Your own fix can be worse than the bug.** The first replacement for the
  RSA modulus regex reported a DSA key as 744 bits. A fabricated number is
  worse than a missing one, because a client acts on it.

---

## 7. Constraints in force

- **API keys are read from the environment only.** Never as arguments, never
  logged, never printed. If a key was ever pasted into an issue, revoke it.
- **No file or branch is deleted or merged on account of a council
  discussion.**
- **The authentication path in `sasan-skills` is not to be touched** — that
  review is separate.
- **PR #4 is not to be merged** without the owner's decision.

---

## 8. First five minutes in Claude Code

```bash
git clone https://github.com/unix0linux/sasan-skills && cd sasan-skills
./tools/run_all_tests.sh              # expect 48 passed, 0 failed, 0 skipped
python3 -I tools/mutate.py --check    # expect 67/67
gh auth login                          # the council
gh issue view 1 --repo unix0linux/zal-os-council --comments | tail -100
```

If either number differs from this document, **that is the first finding of
the session.** Do not start anything else until it is explained.
