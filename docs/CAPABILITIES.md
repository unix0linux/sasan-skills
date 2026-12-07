# What this project can do, measured — and what to build next

Measured on 2026-12-07 by running every tool, not by reading what the skills
say about themselves. Three agents ran in parallel — two over the 26 skills,
one over every prerequisite in the code — and their findings were checked by
hand before anything below was written. Re-run it yourself:

```bash
python3 tools/doctor.py                       # what this machine needs
PYTHON=.venv/bin/python ./tools/run_all_tests.sh
python3 -I tools/claimcheck.py                # every published number vs the tool
```

**Read this table as a snapshot.** It names the environment it was measured
in (an Intel Mac, Python 3.12, no root, no qemu) because the same commit gives
different answers elsewhere — that is the point of the project.

## 1. The 26 skills

| Status | Count | Skills |
|---|---|---|
| **Runs** — every named tool ran and passed, published numbers match | 20 | aeon-benchmark, agent-company, ai-model-negotiator, antivirus-engine, artificial-life-lab, asha, computational-discovery-lab, crypto-trading-systems, deep-web-research, dream-engineering, miras, persian-language-pro, philosophy-religion-reasoner, radio-satellite-comms, space-systems-engineering, zal-autogenesis, zal-bios, zal-javidan, zk-proof-engineering, autonomous-agent-swarm¹ |
| **Runs, numbers corrected in this pass** | 3 | skill-forge (said 7/7, prints 9/9), superforecasting (said 33 tests, runs 38), zal-os (said `deskmarker.py` 12/12, prints 26/26)¹ |
| **Partial** — runs here, part of its claim needs another machine | 2 | kaveh (3 of 12 tests compare against `readelf`/`ldd`: Linux), sasan-world-libraries (live endpoints vary by the minute; 10/15 and 11/15 a few minutes apart) |
| **Needs Linux, root and qemu** | 1 | linux-live-iso-builder (the firewall logic is checked here: 21/21; the five boot tiers are not) |

¹ autonomous-agent-swarm said "22 governance tests"; the file runs 26.
`claimcheck` could not see the bare-integer counts and missed two of the
three N/M ones; its N/M check was rewritten in the same pass and now ties
each number to the tool that prints it.

## 2. The ZAL organs

`tools/zalos/zalcore.py --status`: **11/11 active** — AHURA, ASHA, SIMORGH,
ANUSHE, JAVIDAN, FARSHGARD, DAD, KAVEH, JAMSHID, ARASH, KAYHAN.

"Active" means the organ's tool is present; the evidence column says what
backs it — a test count read now, or "run it yourself". It is **not** a
claim that the organ is used by a mission. See §4.1.

## 3. The image

| | State |
|---|---|
| Text image (tiers 1–5) | built and booted on Linux, 2026-11-28 to -12-05 |
| **Desk image (KDE)** | built on CI and **booted**: SDDM, Plasma and the ZAL window came up and drew (run 47718651534). The marker could not read the window's model (a `QJSValue` on Debian's PyQt6) — fixed in `a0bde93`. **A boot ending in `ZAL-DESK-RENDERED` has not happened yet.** |
| Privacy profile | firewall logic verified by running the script (`torwallcheck`, 21/21); **never booted** |

## 4. What to build next, in order

Each is a gap measured above, not a wish. Highest value first.

1. **Connect the mission runner to the project's own tools.** Today
   `zal.py "audit this repository for quantum-vulnerable keys"` returns
   `[DEMO - not AI research] … audit this repository …` — it echoes the
   goal while `tools/dezh/dezhscan.py`, which answers it, passes in the same
   suite. A tool registry (name, what it answers, how to call it, what its
   exit code means — the 0/1/77 contract already exists) and a router
   (`tools/offload.py` already routes by request) would make the standalone
   mode do real work with no model at all. This is the single biggest step
   from "a collection that is tested" to "a system that acts".
2. **A boot that ends in `ZAL-DESK-RENDERED`.** Re-run the CI boot
   experiment on `a0bde93`, take a `screendump` before the Plasma lock
   screen, and add the DRM modules (`drivers/gpu`) to the build — both
   proven causes, one fixed.
3. **`tools/skillstatus.py`.** Per skill: installed / ready on this
   machine / actually ran / last result — the four claims the desk now
   shows as one. This document is that table made by hand; it should be a
   tool, run in CI, so it cannot go stale.
4. **Bare-integer claims.** `claimcheck` reads N/M and suite totals; it
   cannot read "26 tests" or "12 tests". Three of the four stale numbers in
   this pass were of that kind or adjacent to it. Either the skills write
   counts as N/M against a named tool, or the checker learns `<n> tests in
   <file>`.
5. **One model adapter, two APIs.** `zal.py` speaks Ollama's native API,
   `outsider.py` the OpenAI-compatible one, on the same port. One adapter
   with a contract test against both — and a cost cap enforced at the
   transport, not declared in the router — is what makes a local model and
   an outside one interchangeable.
6. **Boot the privacy profile once.** Everything in it is verified by running
   its scripts, nothing by running the image.
7. **PyQt6 in CI.** The desk window's real path runs only on machines that
   happen to have PyQt6; CI never installs it.

## 5. Install and run

`tools/doctor.py` is the one place. It runs on any Python (including a Mac's
3.7), finds a newer one if it is already installed, and prints only the
commands this machine needs — `apt` on Debian, `brew` on an Apple-silicon
Mac, and on an **Intel Mac** neither, because Homebrew stopped building
there. Its selftest holds `requirements.txt` to the imports in `tools/`, so
the list cannot drift from the code.

| Need | For |
|---|---|
| Python **3.9+** | everything (measured floor) |
| `requirements.txt` — astropy, numpy, sympy, scipy, cryptography, PyYAML, Pillow | the full suite |
| `requirements-desk.txt` — PyQt6 | the desk window |
| OpenSSL 3 (LibreSSL works, fewer key types), ssh-keygen | the post-quantum scanner's selftest |
| gh, logged in | the council, CI |
| Linux, root, debootstrap, grub, xorriso, mksquashfs, qemu | building and booting the image |
