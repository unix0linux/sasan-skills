# Changelog

## 3.2.0 (2026-11-29) — the live CD built by Debian's own live-build, and the fifteen defects in the way

Tiers 1-4 built the live system by hand. Tier 5 uses `live-build`, so the result is an
ordinary Debian 13 with apt, systemd and live-config. Getting there cost fifteen
defects, each found by running the build and each recorded with its evidence in
`tools/liveiso/LIVE-BUILD-DEFECTS.md`.

Five were configuration and belong in any `build.sh`: the `trixie/updates` security path
(404; `debian-security/trixie-security` is 200), a `Contents-*.gz` fetch that 404s and is
only needed for firmware auto-discovery, `live-config-sysvinit` injected by live-build
against `systemd-sysv`, `--debian-installer none` rejected as a flavour, and
`win32-loader` no longer in trixie.

Nine were in live-build itself. The worst writes a stub through a symlink that escapes
the chroot and **overwrites the host's `/bin/true`** (26936-byte ELF replaced by an
18-byte script), leaving the chroot with no `start-stop-daemon` so every dpkg upgrade
aborts. Its isolinux template still symlinks to syslinux paths from 2012; it calls
`rsvg`, removed from librsvg years ago; its gfxboot block is unguarded; and its grub2
El Torito image does not boot and carries no UEFI entry.

One was in the payload: the image shipped a test suite with no `pytest` to run it.

The resolution: let live-build build the chroot and squashfs, then assemble the ISO with
`grub-mkrescue`. `tools/liveiso/build_zal_live.sh` does this end to end.
`verify.py --mode livebuild` boots the result over a serial console and asserts on nine
observable facts — 9/9. Beyond the automated checks the login was used (`uid=1000(zal)`,
Python 3.13.5) and the payload ran inside the booted system: a mission submitted,
executed (`completed_demo`), 6 notes in SQLite, all from the live medium.

One claim in `linux-live-iso-builder` was retracted: it said a sandboxed container
usually cannot run live-build with debootstrap. It can, and now does.

Two guessed assertions were caught in my own verifier before they could pass as proof.
A check for `[live]` in the boot log failed; rather than weaken it, it was replaced with
two strings live-boot actually prints (`/scripts/live`, `filesystem.squashfs`). An
earlier conclusion that no user could log in was my own test error - the password was
never sent - and is corrected here rather than left standing.

Still unproven, and said plainly: UEFI was confirmed as a catalogue entry, never booted
under OVMF; nothing ran on physical hardware; `hostname=` on the kernel line had no
effect while `username=` did, and that is undiagnosed.
## Not adopted — monthly measured run (2026-11-28): plugin release gate
**Verdict: INCONCLUSIVE, so nothing was adopted.** Against the current 15-case baseline (`baseline.v2.json`, miras-2.0.0) the score went 2.504 -> 2.516: 1 better, 0 worse, sign test p = 1.000. Scores are in `tools/bench/candidate.plugincheck.json`. No version bump.

- **What was tried:** `tools/plugincheck.py`, a release gate. It runs the real install path in a throwaway `CLAUDE_CONFIG_DIR`: `claude plugin validate`, `marketplace add`, `install` and `details`. It checks that the versions agree across plugin.json, the marketplace entry, the marketplace metadata and the CHANGELOG, that the two copies of the description match, that the claimed skill count equals `skills/`, and that every frontmatter parses with `yaml.safe_load`. It passed 8/8 labelled defect fixtures. One of those fixtures caught a regex bug in the tool itself while it was being built.
- **What it was expected to improve:** testability across the stack (1.79 in v1). **What changed:** only `plugin-marketplace-publish`, testability 2 -> 3. The install path was executed end to end for the first time and exited 0 at every step. No other frozen case covers release integrity, so one change can move at most one case. A sign test cannot reach significance from a single case.
- **Why the literal comparison against `baseline.v1.json` was not obeyed:** it returns ADOPT (2.182 -> 2.516, 7 better, p = 0.016). Six of those seven gains come from 2.0.0, which was already measured and adopted. Crediting them to this round would be misattribution. A comparison has to be made against the baseline currently in force.
- **Real defect found and left unfixed (because the change was not adopted):** the shipped description says "22 expert agent skills" and "Seven runnable validators". `claude plugin details sasan-skills@sasan-skills` shows **Skills (26)**, and `tools/run_all_tests.sh` runs 24 suites. Anyone can reproduce this with the commands above. It is a one-line correction for the owner to approve.
- **Other observations:** `awaken_check.py` failed in a fresh container with `ModuleNotFoundError: astropy`. It passed 6/6 after `pip install astropy numpy sympy`. The repo declares no Python dependencies, so the check is not reproducible from a clean checkout. After that, `run_all_tests.sh` passed 24/24, and `organ_audit.py` reported 30/30 COVERED.
- **Lesson for the method:** the four cases this task names as weakest (world-libraries, topic-regex, agent-swarm, space-numbers) are no longer the weakest. They now score 2.33-2.67. The frozen 15-case set has saturated on single changes. The weakest open cases are `forecast-calibration` (1.67) and `multi-model-adjudication` (1.83) in benchmark v2. Either the scheduled task should compare against `baseline.v3.json`, or the benchmark needs a v3 with release-integrity and dependency cases.

- **Independent replication (second firing of the same task, same day):** a separate run, unaware of the first, built its own `plugincheck.py` (11/11 self-test cases), scored it on the 18-case `baseline.v3.json` and reached the same result: 2.430 -> 2.439, better 1, worse 0, **p = 1.000, INCONCLUSIVE**. The two scorers changed exactly the same score (`plugin-marketplace-publish` testability 2 -> 3) and found the same "22 skills / Seven validators" defect. Scores in `tools/bench/candidate.plugincheck.v3.json`; that run's code, including the corrected manifests, is on branch `candidate/plugincheck-3.2.0` for the owner to merge or discard. The duplicate firing should be checked in the scheduled-task list.

## 3.1.0 (2026-11-29) — every design-only skill now has a tool
Sixteen skills were documentation with no runnable backing. All sixteen now ship a tool with its own self test, and **every one of them caught a real defect while being built**.

| Skill | Tool | Verified |
|---|---|---|
| persian-language-pro | `persian_lint.py` | 7 labelled cases, fixes checked for idempotence |
| antivirus-engine | `avscan.py` | 8 scanner cases including EICAR; detection only |
| radio-satellite-comms | `radiocalc.py` | 8/8 formulas against published references |
| zk-proof-engineering | `zkdemo.py` | 12/12 Schnorr, Pedersen and Merkle properties |
| ai-model-negotiator | `modelboard.py` | 10/10 adjudication properties |
| crypto-trading-systems | `backtest.py` | 10/10, including no-look-ahead and seed variance |
| artificial-life-lab | `alife.py` | 10/10 against a drift-only null model |
| dream-engineering | `gapcalc.py` | 9/9 feasibility rules |
| philosophy-religion-reasoner | `argcheck.py` | 13/13 validity and fallacy checks |
| skill-forge | `skillcheck.py` | 7/7 rules; the repo passes with 0 fatal issues |
| computational-discovery-lab | `matcheck.py` | 10/10 values from first principles |
| deep-web-research, zal-bios | `srcsearch.py` | 7/7 against live endpoints, 5 of 6 sources answered |
| superforecasting | `tools/zalos/ledger.py` | 18 tests, Brier and calibration |
| agent-company, autonomous-agent-swarm | `teamgen.py` | 11/11, validated through `orchestra.py` |

**Defects the tools found in their own authors' work**, each fixed:
- Two reference values recalled from memory were wrong: the horizon slant range at 408 km (2293 km recalled, 2316.29 km derived) and the electron thermal de Broglie wavelength. Both references are now derived rather than remembered.
- Copper's Debye temperature was computed from the arithmetic mean sound speed instead of the 1/v³ Debye average, a 48% error from the wrong input.
- A Schnorr test proved over one message and verified against another; the failure was message binding working correctly.
- A backtest assertion encoded a belief that a trend strategy cannot beat buy-and-hold on a random walk. It can, on a single path. The test now checks the real property: results swing by more than 50 points across twenty seeds.
- Budget rounding pushed a generated team one cent over its parent budget, and `orchestra.py` rejected it.
- `ZAL-TEST-SUITE` now runs **24 suites, 24 passing**.

## 3.0.0 (2026-11-29) — ZAL OS 1.0-alpha boots
- **`PROFILE=zalos` builds a bootable image that reaches the operator interface**, not a login prompt. Verified 9/9 in QEMU: hybrid BIOS+UEFI, squashfs+overlay root, ZAL-CORE status on the console, **11/11 organs active**, and the question the specification asks for — «چه چیزی می‌خواهید خلق شود؟».
- Added `tools/zalos/zalcore.py` (ZAL-CORE): the operator interface and mission router. It reports only the organs whose tools are actually installed, each with its evidence, and prints ABSENT for the rest. A path typo was caught by exactly this during the build.
- Added `tools/run_all_tests.sh` (ZAL-TEST-SUITE): one command, **11 suites, 11 passing**.
- Added `SECURITY-MANIFEST.md`: fifteen limits enforced in code with their tests, the limits that depend on the operator, what is deliberately absent, and the known weaknesses — including the ones that do not work.
- Added `--mode zalos` to the image verifier.
- Against the full ZAL OS specification this is an **alpha** and is labelled one. Not delivered: ARM64, a graphical environment, per-agent isolation, declarative rebuild, distributed continuity.

## 2.7.0 (2026-11-29) — KAVEH, and an honest inventory
- Added `tools/inventory.py`, which does what the ZAL OS specification asks for before any further building: separate implemented capabilities from described ones. **Result: 25 components, 5 verified, 4 implemented, 16 design only — 64% of the collection is documentation.** That number now decides what gets built next.
- Added `kaveh` with `tools/kaveh.py`, built as a tool rather than a 26th document. It identifies formats by magic, parses the ELF header, section table and `DT_NEEDED` dependencies from first principles, computes Shannon entropy per section to detect packed or encrypted regions, and classifies extracted strings. Executes nothing it analyses.
- Validated against `readelf -h`, `readelf -S` and `ldd` on real system binaries: entry point, section count, section names and dependency list all match. 12 tests.
- A test caught a real crash on a truncated ELF header. Malformed input is the normal case in reverse engineering, so the parser now reports the file as damaged instead of raising.

## 2.6.0 (2026-11-29) — a privacy profile, six of nine verified
- `PROFILE=privacy` adds Tails-like properties to the Debian live builder, each measured by a self test that runs on every boot.
- **Verified:** amnesic overlay root; zero swap; host disks never auto-mounted; Tor installed and active; a per-boot self test; and **LUKS encrypted persistence that survived a reboot** — a marker written on one boot was read back on the next.
- **Not working, and said so:** the transparent Tor firewall. The image boots the host Ubuntu kernel with a Debian userspace, `iptable_nat` will not load, the NAT table never appears, and the redirect into Tor is not in force. This profile is not anonymity.
- **Not verified:** MAC randomisation (the service runs; the QEMU NIC kept its default address) and the RAM wipe at shutdown (installed, but nothing here can observe memory after power off).
- Four real defects found and fixed while building it: kernel modules were copied one directory level too high so modprobe never found them; Ubuntu ships `.ko.zst` and Debian `.ko.xz`, and busybox `insmod` reads neither; `iptables-nft` and `iptables-legacy` need different modules; `modules.dep` must be rebuilt inside the live system.
- `USE_ROOTFS_KERNEL=1` selects the live root's own kernel, which is the correct architecture and the real fix for the firewall. That path is unfinished: it currently stops at `no live medium found`.

## 2.5.0 (2026-11-28) — a real Debian live CD, and ten languages
- **Tier 3 live CD**: `tools/liveiso/build_debian_live.sh` builds a Knoppix-style image — a full Debian 12 root in squashfs, mounted read-only with an overlayfs upper layer in tmpfs, assembled by a busybox initramfs that scans for the medium, then `switch_root` into systemd. **8/8 verified**, ending at a real `MIRAS-live login:` prompt over serial.
- `verify.py --mode debian` checks medium discovery, the squashfs+overlay root, live-root assembly and the login prompt, on top of the existing structure and boot checks.
- Three real defects found and fixed while building it: `console=` order sent all output to the graphics console and left the serial log empty; `--variant=minbase` omits **udev**, so systemd never created `/dev/ttyS0` and `serial-getty` timed out with no login prompt; Ubuntu ships `.ko.zst` modules that busybox `insmod` cannot read and must be decompressed into the initramfs.
- **Guides in ten languages** under `docs/`: English, Persian, Arabic, Spanish, French, German, Russian, Chinese, Hindi and Turkish. Each says the same thing in the same order — the idea, the three live tiers, build and verify, and the boundaries. The English is the reference if a translation drifts.

## 2.3.0 (2026-11-28) — JAVIDAN v2
- Added `zal-javidan` and `tools/javidan/javidan2.py`. The v1 cryptography was sound and survived a 10/10 adversarial battery run here: wrong password, tampered ciphertext, tampered salt, tampered nonce, truncation and bad magic all rejected; no overwriting; no identity-folder reuse.
- **Closed gap 1 — backup and identity were unconnected.** ZJV1 carried no key id and no signature, so anyone with the password could produce a file that restored cleanly, and a restored file could not say whose it was. ZJV2 names the owning key in the header (inside the AEAD associated data) and signs the whole record with the Ed25519 identity. Restoring with the wrong vault now fails with an explicit mismatch.
- **Closed gap 2 — the promised recovery test did not exist.** `verify` restores to a temporary file, compares the SHA-256 against the original, checks the signature, writes nothing beside the user's files, and deletes the copy. A backup nobody has restored is a hope, not a backup.
- ZJV1 files still restore and are reported as unsigned with unprovable origin rather than silently treated as equivalent. 15 tests pass.

## 2.2.1 (2026-11-28)
- `linux-live-iso-builder` was the oldest skill in the collection and had never been tested. It is now backed by `tools/liveiso/`: `build_min.sh` builds a hybrid BIOS+UEFI ISO and `verify.py` boots it in QEMU over serial and asserts the boot marker. **5/5 checks pass** — ISO built (11.6 MiB), El Torito carries both BIOS and UEFI images, GRUB 2.12 started, the default entry ran.
- The skill now states plainly what the verification covers (structure, hybrid boot path, GRUB execution) and what it does not (a full Debian live system needs live-build, debootstrap, root and loop devices, which a sandbox cannot provide). `verify.py --iso yourimage.iso` applies the same five checks to an ISO built elsewhere.

## 2.2.0 (2026-11-28) — ZAL OS 0.2
- Added `zal-os` and `tools/zalos/`: a bounded local mission runtime plus the **ANUSHE prediction ledger**, the thing the benchmark named as the collection's weakest point. Predictions are recorded with a probability, resolved once and never rewritten, then scored by Brier, skill against the base rate, and calibration bins. Agents below five resolved predictions are reported as too few to rank, and ranked agents' proposals are weighted by track record. 18 tests.
- Demonstrated on 60 resolved predictions: two agents with the same hit rate scored 0.063 and 0.383; the calibration table showed the 0.8–1.0 bin predicting 0.892 against an observed 0.576. Confidence that does not track truth is punished.
- Fixed a real integration hazard: ZAL OS 0.1 used `if not validate(m): raise`, correct for a boolean validator and inverted for one returning a list of errors — the MIRAS `tools/asha.py` returns `[]` when valid, so every valid message would have raised. 0.2 adapts to both conventions, with a test for each.
- Ran the requested missions: the demo mission completed 6 agents; the `--model llama3.2` run failed with `Connection refused`, since no Ollama server is present in this environment. Reported as a failure rather than simulated.
- **Verdict: INCONCLUSIVE** (2.430 -> 2.541, better 4, worse 0, sign test p=0.125). Capability kept, no stack improvement claimed. Note for the method, recorded but deliberately not applied to rescue this result: the sign test ignores effect size, so a +1.17 gain on one case counts the same as +0.01. A signed-rank test would be the principled upgrade and should be decided on its merits in a later round, not chosen because it would change this verdict.

## 2.1.0 (2026-11-28) — ASHA
- Added `asha`, the cognitive language and agent protocol in nine layers (BUN, MANAH, ASHA, DAD, SIMORGH, AFARIN, ANUSHE, FARSHGARD, ZAL), with `tools/asha.py`: 15 protocol cases plus duplicate-id replay detection, all passing. ZAL-MSG/1 becomes a legacy dialect.
- Enforced beyond the draft spec: SPAWN and EXEC messages that claim `executed` or `granted` are rejected (a request is not a receipt); boolean `confidence` is rejected; dialect namespaces are checked; secrets and authority-escalation payloads are rejected.
- **Benchmark expanded to v2 (18 cases)** after it twice reported it could not see a change. Added: `agent-message-protocol`, `multi-model-adjudication`, `forecast-calibration`. The baseline was re-scored on the full expanded set, as the method requires.
- **Verdict: INCONCLUSIVE** (2.430 -> 2.448, better 1, worse 0, p=1.000). The capability is kept, no stack improvement is claimed. The expansion revealed the two new weakest cases: `forecast-calibration` 1.67 and `multi-model-adjudication` 1.83 — nothing in the repo records a prediction, resolves it, or scores a model's track record.

## 2.0.0 (2026-11-28) — MIRAS
The collection is named **MIRAS (میراث)**. ZĀL is the creator; MIRAS is the inheritance.

**Unified.** Six overlapping meta-layers — `sasan-master`, `genesis-architect`, `apeiron-omega`, `pre-genesis`, `zal-origin`, `impossible-problem-solver` — merged into one core skill, `miras`. 27 skills -> 22, one entry point.

**Weaknesses fixed with runnable checks, not prose:**
- `tools/libcheck.py` calls all 15 documented library endpoints: 12 verified; Gutendex, Library of Congress and Gallica are unreachable from a sandbox and are now documented as such with alternatives, instead of promised.
- `tools/topicmatch.py` replaces bare-substring matching with word-bounded patterns and 15 labelled cases, including the exact strings that broke the old version. 0 false positives, 0 false negatives.
- `tools/space_check.py` recomputes 7 published figures against NASA fact-sheet and IAU reference values; 7/7 pass, max relative error 4.9e-04. Isp ranges corrected to sourced NASA Glenn values.

**Benchmark verdict: ADOPT.** Baseline 2.182 -> 2.504 on the 15 frozen cases; six improved, none regressed; sign test p = 0.031. `tools/bench/candidate.miras.json` becomes the new baseline. This is the first change in this repository whose improvement was measured rather than claimed.

## 1.14.0 (2026-11-28)
- Added `zal-autogenesis` plus two enforcing validators: `tools/zalmsg.py` (ZAL-MSG/1 — evidence required on REPORT/CHALLENGE/DECIDE, secrets rejected, authority-escalation and oversight-disabling payloads rejected) and `tools/orchestra.py` (DAG, child authority never exceeding parent, child budgets inside parent share, depth/agent/cost/retry caps, acceptance test required per task, nothing runnable after STOP). 22 tests pass.
- **Benchmark verdict: INCONCLUSIVE** (baseline 2.182 -> 2.238, better 1, worse 0, sign test p=1.000). One case improved (`agent-swarm-architecture` 1.83 -> 2.67), none regressed, so the capability is kept, but **no improvement to the stack is claimed**. The benchmark is telling us it has no case covering governance enforcement; that gap goes to benchmark v2 rather than being patched into the frozen set.
- Candidate scores recorded in `tools/bench/candidate.autogenesis.json`.

## 1.13.1 (2026-11-28)
- Added `tools/bench/baseline.v1.json`: the real AEON benchmark — 15 tasks from actual use, scored on observed outcomes, including five the stack handled badly. Baseline mean 2.18/3; weakest criterion testability 1.79.
- The monthly scheduled task now scores a candidate on these frozen cases and must obey the verdict; rejected attempts are recorded rather than discarded.

## 1.13.0 (2026-11-28)
- Added `aeon-benchmark`, closing the last structural gap: measured evolution instead of assumed improvement.
- Added `tools/bench.py` with 12 passing tests — rubric validation, per-case deltas, sign test, regression and critical-defect blocking.
- Added `tools/organ_audit.py`: maps the 30 ZAL Omega-infinity cognitive organs onto the skills that exist and reports COVERED / WEAK / GAP.

## 1.12.0 (2026-11-28)
- ZĀL Ω: added the three engines the stack lacked — `dream-engineering` (technology-gap measurement and a plain feasibility verdict), `artificial-life-lab` (digital evolution, emergence, cognitive architectures), `space-systems-engineering` (mission design, propulsion trades, habitats, autonomy).
- `zal-origin` 2.1: full Ω command set as a routing table into the stack.

## 1.11.0 (2026-11-28)
- Added `zal-bios`: biomedical discovery from the published literature — ten research organs including REJECTOR and ETHOS, a ten-step discovery protocol, source vetting with retraction and replication checks, evidence grading, and an HIV preventive-vaccine mission scoped to literature synthesis, gap analysis and expert-reviewed hypotheses. Explicitly excludes pathogen, immunogen-construct and wet-lab work.

## 1.10.0 (2026-11-28)
- `zal-origin` 2.0: seventeen cognitive organs (adds SOPHIA, ABYSS, PRISM, MNEMOSYNE), ZAL:: operational commands, a proof standard for the capability audit, bounded child agents that cannot widen their own permissions, and explicit lawful-access limits for ABYSS.
- Added `tools/awaken_check.py`: runnable environment validation that reproduces known physical and mathematical results and reports relative error.
- Added the ZĀL logo.

## 1.9.0 (2026-11-28)
- Added `zal-origin`: top-level operating protocol that routes the creation stack (zal -> pre-genesis -> apeiron-omega -> genesis-architect -> sasan-master), with a real-capability audit, the nine-step genesis cycle plus abandonment criteria, twelve roles, the four states of missing information, the four kinds of impossible, and versioned architecture with rollback.

## 1.8.0 (2026-11-28)
- Added `pre-genesis`: the layer before a problem exists — question genesis, blind-spot analysis, language and notation genesis, alternative logics, inference from traces, and the substrate rule.

## 1.7.0 (2026-11-28)
- Added `apeiron-omega`: recursive meta-architecture with twelve modules around one core (NOESIS, OMNIS, VERITAS, NEXUS, ORACLE, FORGE, PRISM, CHRONOS, AEON, COSMOS, AXIOM, GENESIS), each producing an inspectable artifact.

## 1.6.0 (2026-11-28)
- Added `genesis-architect`: GENESIS first-principles architect doctrine with a nine-step creation sequence, invariant laws, explicit limits and a self-evolution loop.
- Added `computational-discovery-lab`: frontier computational research for materials, space/planetary mapping and quantum computing, with method validation before any new claim.
- Added `ai-model-negotiator`: multi-model routing, parallel polling, evidence-based adjudication, structured debate and a per-model scoreboard.

## 1.5.0 (2026-11-28)
- `autonomous-agent-swarm` 2.0: multi-source research engine, do-the-real-work fallback ladder, weekly market and competitor intelligence, invention engine, own library and database, daily agent council, SAL agent language, monthly self-update, 99% autonomy-rate target.

## 1.4.0 (2026-11-28)
- Added `autonomous-agent-swarm`: self-organising agents with a deliberate thinking engine, owner-set autonomy policy, code, APIs, other AI models, and server-scale operation.

## 1.3.0 (2026-11-28)
- Added `agent-company`: run a company's work with a team of specialist agents, with review and approval gates and generated infrastructure.

## 1.2.0 (2026-11-28)
- Added `philosophy-religion-reasoner`: careful, independent, even-handed reasoning about philosophy and religion.

## 1.1.0 (2026-11-28)
- Added `skill-forge`: builds, validates, publishes and grows a skill collection for anyone on any topic.
- Fixed plugin manifests: `plugin.json` filled in, `marketplace.json` moved to `.claude-plugin/`.

## 1.0.0 (2026-11-28)
- First release: 11 skills.
