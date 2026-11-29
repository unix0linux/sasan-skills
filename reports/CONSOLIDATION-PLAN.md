# Consolidation review — the seven "agent organisation" skills

Draft authority only. Nothing in `skills/` was edited to produce this document. Written 2026-11-29
against the repo as it stands (26 skills, baseline `tools/bench/baseline.v3.json`, 18 frozen cases,
mean 2.430).

Scope: `miras`, `autonomous-agent-swarm`, `agent-company`, `zal-autogenesis`, `asha`, `zal-os`,
`ai-model-negotiator`.

---

## Verdict up front

**DO NOT MERGE.** No skill-level collapse is justified by the evidence. Instead: **four scoped
deduplication/repair edits**, listed in section 4, which remove the real duplication (one block,
~16 sentences) without deleting a skill, without changing a single `description`, and without
orphaning a tool.

Three independent findings drive this, each measured rather than asserted.

### Finding 1 — the vocabulary overlap is boilerplate and domain language, not duplicated function

The 0.249 / 0.232 / 0.207 figures include YAML frontmatter, which contributes six identical tokens
(`author`, `license`, `metadata`, `description`, `name`, `version`) plus `Sasan` and `MIT` to all
325 pairs. Recomputing with frontmatter and English stopwords stripped:

| pair | reported | frontmatter stripped |
|---|---|---|
| `asha` ↔ `zal-autogenesis` | 0.249 | 0.233 |
| `autonomous-agent-swarm` ↔ `miras` | 0.232 | 0.197 |
| `agent-company` ↔ `autonomous-agent-swarm` | 0.207 | 0.165 |
| `deep-web-research` ↔ `sasan-world-libraries` | *(not flagged)* | **0.166** |
| `dream-engineering` ↔ `miras` | *(not flagged)* | **0.157** |
| `aeon-benchmark` ↔ `miras` | *(not flagged)* | **0.139** |

The control case is decisive: `deep-web-research` ↔ `sasan-world-libraries` sits at the *same*
overlap level as `agent-company` ↔ `autonomous-agent-swarm`, and nobody proposes merging those two,
because one searches non-indexed databases and the other searches library catalogues. They share
vocabulary (`archive`, `catalogue`, `provenance`, `source`) because they share a domain.

The same is true here. The shared terms in the top pair `asha` ↔ `zal-autogenesis` are:
`acceptance, authority, budget, contract, council, decision, evidence, oversight, permission,
message, mission, agents, approval` — the governance vocabulary of the whole collection. Any two
skills that both discuss agents under a budget will score high. The metric is measuring the
collection's house style.

Note also that `miras` scores above median against *every* skill it routes to (`dream-engineering`
0.157, `aeon-benchmark` 0.139, `zal-bios` 0.139). That is the expected signature of a router that
names its destinations, not evidence of duplication.

### Finding 2 — literal duplication is 2.8% of the corpus and sits in one block

Measured: 570 sentences of ≥6 words across the seven bodies (frontmatter excluded); 16
near-duplicate sentence pairs at difflib ratio ≥ 0.70.

| pair | near-dup sentences | what they are |
|---|---|---|
| `miras` ↔ `autonomous-agent-swarm` | **9** | the nine-step thinking engine + the bias list, near-verbatim |
| `zal-autogenesis` ↔ `asha` | **4** | real-agent-count-zero, message field list, secrets clause, council minutes |
| `miras` ↔ `zal-autogenesis` | 1 | both cite `aeon-benchmark` |
| `autonomous-agent-swarm` ↔ `zal-autogenesis` | 1 | both describe what `orchestra.py` enforces |
| `miras` ↔ `ai-model-negotiator` | 1 | the "decide, confidence, counter-argument, reversal trigger" line |
| **`agent-company` vs anything** | **0** | — |
| **`zal-os` vs anything** | **0** | — |

`agent-company`, `zal-os` and `ai-model-negotiator` have essentially no duplicated prose with the
rest of the family. 9 of the 16 pairs are a single section (`miras` §4 vs `autonomous-agent-swarm`
§3). Deleting a skill to remove one duplicated section is a disproportionate instrument.

### Finding 3 — merging degrades triggering, which is the function `description` performs

The seven `description` fields catch disjoint trigger families:

| skill | trigger phrases it owns |
|---|---|
| `miras` | "start any complex, ambiguous, unprecedented or high-stakes mission" |
| `autonomous-agent-swarm` | "autonomous agents, agent swarm, self-organising AI company, agents that research, think, invent and decide" |
| `agent-company` | "build a company of agents, multi-agent team, automate a business, run a project end to end" |
| `zal-autogenesis` | "autonomous mission execution, multi-agent orchestration, agent task graphs, agent message protocols" |
| `asha` | "agent message protocols, multi-agent collaboration, council procedure, evidence discipline, versioned dialects" |
| `zal-os` | "running agent missions locally, agent track records, forecast calibration, prediction ledgers" |
| `ai-model-negotiator` | "multi-model orchestration, model routing, comparing or negotiating between AI models, LLM-as-a-council, second opinions from other AIs" |

Two of these are plainly about other subjects:

- **`ai-model-negotiator` is not about agent organisation at all.** It is about *other vendors'
  models*: SDK endpoints, OpenRouter, Ollama/llama.cpp/vLLM, price per million tokens, rate limits,
  data-handling terms, provider failover. "Second opinions from other AIs" shares no phrasing with
  "run a project end to end".
- **`zal-os` is a shipped runtime, not a doctrine.** Its body is a CLI (`zal.py --scoreboard`), a
  QEMU verification table, and a Brier-score prediction ledger. Its triggers ("forecast
  calibration", "prediction ledgers") would be buried in a 500-line mission-doctrine file.

For the remaining five, a merged file would be ~575 lines (635 minus the ~60 genuinely duplicated).
That is roughly six times the current median skill length, and it is loaded in full whenever any
one of those triggers fires. The repo's own benchmark skill states the cost in `aeon-benchmark` §0:

> "Newer, longer and more complex are not evidence; they are usually the opposite, since each added
> instruction competes for the model's attention with every other one."

And `miras` §3 names the exact failure a merged file would institutionalise:

> "**Running a deep layer on an ordinary problem produces impressive text and no result.**"

There is also a direct contradiction that a merge cannot resolve without a mode switch. `agent-company`
Hard rules: *"Humans approve consequential actions… Agents prepare; the owner decides."*
`autonomous-agent-swarm` §0: *"Inside it, no per-action approval."* These are opposite operating
modes serving different requests. A merged skill must carry both and choose — which is one more
instruction competing for attention, and a new failure mode (picking the wrong mode) that does not
exist today.

---

## 1. Unique-contribution inventory

This is the deliverable that matters. An item is listed as unique when it appears in that skill and
in none of the other six. Line numbers are of the current files.

### 1.1 `miras` — 10 unique items

| # | Item | Lines | Quote |
|---|---|---|---|
| M1 | The six invariants, including the creation-stops list | 17–23 | "**Truth outranks the claim of power.** Keep observation, inference, probability, hypothesis and imagination separate and labelled in every output." / "**Creation stops** at: harm to people, weapons, malware or intrusion; systems that deceive about what they are…" |
| M2 | AWAKEN, the 7-step mission opener, and the `awaken_check.py` binding | 25–32 | "**A tool is available only when a call to it has succeeded.** `tools/awaken_check.py` is the runnable version: it validates the environment by reproducing known physical and mathematical results and reporting the error." |
| M3 | The depth ladder table (0 Route / 1 Build / 2 Architect / 3 Pre-genesis) with its anti-ceremony warning | 34–41 | "Running a deep layer on an ordinary problem produces impressive text and no result. That failure belongs to this core, not to the layers." |
| M4 | Decompose to irreducibles, then find the *unstated relations* | 57 | "Then find the **relations nobody has stated**: dependencies, trade-offs, symmetries, shared bottlenecks. New structures come from recombining across relations, not from listing parts." |
| M5 | Governing laws with numbers; hard limits vs current practice | 58 | "'Energy is a problem' is not analysis; 'this needs 40 MJ/kg and the best battery is 1 MJ/kg' is." / "Most 'impossible' problems are the second mislabelled as the first." |
| M6 | When to build a tool, and the pre-code I/O contract | 60 | "a tool whose acceptance test was written afterwards usually passes it." / "**A tool that proves something is worth more than a document that asserts it**" |
| M7 | Validate by reproducing a known result; fix causes not symptoms | 62–63 | "a method that cannot recover what is already known cannot be believed on the unknown." / "If a fix needs three more fixes, the architecture is wrong — return to step 2." |
| M8 | **The four states of missing information** (Hidden / Nonexistent / Unknown / Inaccessible) | 67–73 | "most systems collapse all four into 'not found'" / "**Nonexistent** (never recorded) \| Stop searching. Original work begins here: design the measurement" |
| M9 | **The four kinds of impossible** + the dated-fact half-life schedule | 74–75 | "*logically* impossible — never pursue… an *imaginative* limit — nobody has conceived it yet, and this is the actual target." / "prices and availability in days, tool and API behaviour in weeks, research frontiers in months, mathematics indefinitely." |
| M10 | **Pre-genesis** (§7) and the **routing table** (§8) | 77–99 | "*whatever your language or data structure cannot express, you will not think*" / "**Build language only when existing words provably obstruct**, and test it: re-express three known results in the new notation." / "**Demand that every new construct forbid something.** A framework that explains everything explains nothing." |

### 1.2 `autonomous-agent-swarm` — 13 unique items

| # | Item | Lines | Quote |
|---|---|---|---|
| S1 | The anti-impersonation operational list | 17 | "No automated account creation, CAPTCHA solving, fake identities, accepting terms on the owner's behalf, or scraping against a site's terms." |
| S2 | Unit lifecycle rules + standing units for any topic | 23–24 | "create a unit when a workstream needs 3+ specialists, merge units that mostly exchange work, dissolve a unit when its objective is met." |
| S3 | `swarm/registry.yaml` field schema + role-card template | 25 | "id, role, unit, mission, tools, model, budget used, status, performance score." |
| S4 | **`autonomy.yaml`: the five autonomy levels and the whole policy block** | 27–44 | "`level: 3 # 0 advise · 1 draft for approval · 2 act on reversible things · 3 act within budgets and allowlists · 4 broad autonomy (sandboxes only)`" + `escalate_always`, `escalation_mode: daily_digest`, `kill_switch`, `audit_log` |
| S5 | **The 99% mechanism**: autonomy rate as a metric, and how to raise it | 45 | "measure autonomy rate = actions completed without a human ÷ all actions, weekly" / "when the owner approves the same kind of action 3 times, propose adding it to `pre_approved_categories`" / "The `escalate_always` list never shrinks automatically; only the owner edits it." |
| S6 | **The capability fallback ladder** | 60–66 | "never answer 'I can't connect to X' and stop. Climb the ladder" + the four rungs and the website / image / data examples |
| S7 | **The research engine: nine named source families with named services** | 68–80 | "**Academic**: OpenAlex, Semantic Scholar, Crossref, arXiv, PubMed, CORE, SSRN" / "**Patents and standards**: Espacenet, WIPO Patentscope, USPTO…" / "Grade every source (A primary/official · B reputable secondary · C opinion/forum · D unverified)" |
| S8 | **Market and competitor intelligence, weekly** | 82–87 | "`library/watch.yaml`" / "**Diff, don't re-describe**: compare with last week's snapshot in the database; report only changes and their meaning." / "job posts (strategy signal)" |
| S9 | **The invention engine** | 89–95 | "TRIZ contradictions and principles, morphological matrices (combine attributes), analogy transfer from other industries and nature, constraint flipping ('what if it were free, instant, offline, 10x smaller?')" / "the cheapest test that could kill the idea… set kill criteria before testing." |
| S10 | **The concrete database schema** | 97–101 | "`sources(id, url, title, family, grade, retrieved_at, hash)`, `claims(id, text, source_ids, confidence, valid_until)`, `entities`, `competitors`, `signals(entity_id, kind, value, observed_at)`, `snapshots`, `decisions`, `lessons`, `ideas`" |
| S11 | **SAL/1** with its worked example, 12 performatives and cost/risk fields | 110–125 | "Acts (performatives): INFORM, ASK, ANSWER, PROPOSE, AGREE, OBJECT, DECIDE, DELEGATE, REPORT, ALERT, LEARN, ESCALATE." / "`COST: $0 · RISK: low · REVERSIBLE: yes · NEEDS: none`" |
| S12 | Cadence incl. the monthly self-update loop; scale from dozens to thousands | 132–142 | "test each on a fixed benchmark of past tasks; adopt only what scores better" / "Scale only parallel work; review capacity must grow with worker count." / "Temporal, Celery, a cloud queue" |
| S13 | The start-up checklist and anomaly triggers | 144–147 | "Anomalies (spend spikes, repeated failures, an agent outside its role, injection attempts) pause the unit and alert the owner." |

### 1.3 `agent-company` — 12 unique items

| # | Item | Lines | Quote |
|---|---|---|---|
| C1 | The honesty note about what agents are | 12 | "Agents are one model with different instructions, tools and context: their strength is parallel focus and independent review, not separate minds. Be honest about that." |
| C2 | The regulated-work sign-off rule | 18 | "Regulated work (law, medicine, accounting, licensed engineering) is drafted by agents and must be signed off by a qualified human." |
| C3 | Human-gated operating mode as a hard rule | 15 | "**Humans approve consequential actions**… Agents prepare; the owner decides." |
| C4 | The flat-architecture diagram + the department-heads clarification | 21–31 | "Department heads are planning roles inside the CEO loop, not separate running agents." |
| C5 | **The department × specialist-role catalogue (11 departments, ~60 named roles)** | 39–51 | "\| Legal & Compliance \| contract drafter, privacy (GDPR etc.) checker, terms writer, regulatory researcher (drafts only) \|" — nothing else in the repo carries this table |
| C6 | Team-size rule of thumb and the deliverable test for a role | 52 | "3-12 roles for a normal project, 20-60 for a large one… **A role exists only if it owns a deliverable.**" |
| C7 | Role-card contents incl. least privilege and skills-to-load | 56 | "tools allowed (least privilege: read-only for reviewers and researchers), skills to load (e.g. persian-language-pro, superforecasting…)" |
| C8 | The `company/` workspace layout and board columns | 34, 61, 68 | "`company/BOARD.md` (task, owner role, wave, status, output, reviewer, verdict)" |
| C9 | Quality-gate mechanics with the one-retry rule | 67 | "a different reviewer agent checks each output… Verdict: accept, fix (send back once with findings), or escalate to the owner." |
| C10 | **The `.claude/agents/<role>.md` subagent file format and precedence rule** | 73–83 | "`tools: Read, Grep, Glob, WebSearch, WebFetch, Write` / `model: sonnet`" / "project agents (`.claude/agents/`) override user agents (`~/.claude/agents/`)" — the only operational Claude Code wiring in the collection |
| C11 | Environment branches: Claude Code / Claude apps / Agent SDK / scheduled tasks, and the externalised-memory rule | 84–87 | "**Memory**: everything durable lives in the workspace files… not in any agent's head; every new wave reads them." |
| C12 | Cross-department consistency check and model tiering | 90, 93–95 | "checks consistency across departments (numbers, names, promises, brand)" / "If quality drops, add review gates before adding agents." |

### 1.4 `zal-autogenesis` — 11 unique items

| # | Item | Lines | Quote |
|---|---|---|---|
| G1 | **The enforcement table** (rule → validator) and its justification | 14–20 | "**This skill ships enforcement, not advice.**" / "A governance rule that only exists in prose is a rule nobody enforces at three in the morning on the two-hundredth task." |
| G2 | **Scope ≠ permission** | 26 | "**The employer's command sets the mission's scope — it is not unlimited permission.** A broader goal does not widen authority; only the employer does, explicitly." |
| G3 | The agent-contract field list, incl. `resource cap` and `expiry` | 30 | "id, parent, speciality, input, output, acceptance test, dependencies, permissions, resource cap, expiry." |
| G4 | No decorative agents | 31 | "**never create an agent with no task**. Decorative org charts cost tokens and produce nothing." |
| G5 | **Central-scheduler spawning with atomic accounting** | 33 | "Spawning goes through the central scheduler with atomic resource accounting — never agent-to-agent, which is how runaway trees start." |
| G6 | ORCHESTRA scheduling details; wave plan inspected before running | 37–39 | "a cycle is a design error, not a runtime problem to survive." / "Merge duplicate tasks." / "`orchestra.py` returns the wave plan and the maximum parallelism, so the schedule is inspected before anything runs." |
| G7 | **ZAL-MSG/1** field list and its 8 kinds, with `tools/zalmsg.py` | 41–49 | "Kinds: `PROPOSE, ASSIGN, REPORT, CHALLENGE, VOTE, DECIDE, BLOCK, STOP`." — *superseded in principle; see §4.1* |
| G8 | SYNOD's honesty clause about simulated councils | 52 | "A real council needs real agents; otherwise call it multi-role analysis and say so." |
| G9 | **The access-scoped shared ledger with no silent overwrite** | 54–55 | "**Access-scoped, not a public pile of secrets**… Version conflicts are resolved by recording both versions and reviewing, never by silent overwrite." |
| G10 | AUTOPILOT: the whole pipeline on one line + the two-cycle stall rule | 57–59 | "`idea → contract → task graph → team → execution → council at decision points → prototype → independent test → bounded correction → delivery`" / "With no progress after two cycles, take an alternative route or report the obstacle." / "**Never claim activity after the session ends without the infrastructure to back it.**" |
| G11 | **The AEON release gate and the irreducible-approval clause** | 61–66 | "**Changing authority scope, safety policy, base model or access permissions requires separate, explicit approval, and no agent may alter stop or oversight controls.**" / "For medicine, biology and high-risk physical systems, keep theoretical analysis separate from real experimentation" |

### 1.5 `asha` — 10 unique items

| # | Item | Lines | Quote |
|---|---|---|---|
| A1 | The anti-mythology disclaimer | 12 | "**but it is not a historical reconstruction**, and nothing here should be presented as one… the protocol stands on what it enforces, not on its etymology." |
| A2 | **The nine-layer table** with what each layer carries | 22–33 | "\| **FARSHGARD** (فرشگرد) \| Dialect proposal, version change, test, rollback \|" |
| A3 | **MANAH/ASHA separation — thought is not stored with evidence** | 34 | "what is thought is never stored in the same place as what is shown. A claim that drifts into the evidence layer without provenance is how a system starts believing itself." |
| A4 | The ASHA message contract: 8 required + 4 optional fields, **14 kinds**, JSON example | 36–42 | "Kinds: `TASK PROPOSE CLAIM QUESTION CHALLENGE EVIDENCE VOTE DECISION SPAWN EXEC RESULT STOP DIALECT UPDATE`." |
| A5 | **SPAWN/EXEC are requests, never a grant and never a receipt** | 46 | "A message asserting `executed: true` or `granted: true` is rejected: permission comes from the host, and proof of execution comes from a result, not from the asker." |
| A6 | Typed-confidence enforcement | 45 | "`confidence` is a number in [0, 1] — a boolean is not a number, and that mistake passes silently in most hand-written checks." |
| A7 | **Duplicate-id replay protection** | 49 | "**Duplicate ids are not re-executed.** Replay is a real failure mode in agent systems, and idempotency has to be checked, not hoped for." |
| A8 | "The test outranks the vote" as council law | 54 | "**The test outranks the vote**… Report an unresolved dispute as unresolved rather than forcing a decision the evidence does not support." |
| A9 | **FARSHGARD: namespaced versioned dialects** | 59–61 | "A specialist dialect (`asha.bios`, `asha.cosmic`, `asha.math`) gets its own namespace, a version, type definitions, a valid example and an incompatibility test, and puts its specialised fields inside `body`…" / "**No dialect may remove DAD or any oversight capability.**" |
| A10 | The awareness/execution/construction prohibition | 67 | "**Claims of awareness, of agent execution, or of physical construction without evidence are forbidden.**" |

### 1.6 `zal-os` — 9 unique items

| # | Item | Lines | Quote |
|---|---|---|---|
| O1 | It is a bounded runtime with a real CLI and hard dependency floor | 12–19 | "Python 3.10+, no third-party packages. Runs in `tools/zalos/`." / "`python3 zal.py --scoreboard \| --calibration`" |
| O2 | The demo-model honesty rule | 20 | "`demo` is the default model: it exercises the message flow and produces **no real research**. A demo result is never presented as a finding." |
| O3 | **The reality table** — each organ mapped to what it actually is | 24–29 | "\| **DAD** \| Model critique, which is **not** independent proof of truth \|" / "\| **AHURA** \| Synthesis over at most the first 12 proposals \|" |
| O4 | "Absent, and not claimed" + non-instantaneous stop | 30 | "Stopping is a `STOP` file; in-flight requests may run to completion or timeout, so stopping is not instantaneous and should not be described as if it were." |
| O5 | **The prediction ledger / memory that learns**, with its guards and measured demo numbers | 32–40 | "**A resolution is never rewritten** — a ledger you can edit after the fact measures nothing." / "an agent with fewer than five resolved predictions is reported as *too few to rank*. Refusing to rank is part of the measurement." / "a calibrated agent scored 0.063 and an overconfident one scored 0.383 on identical outcomes, and the calibration table showed the 0.8–1.0 bin predicting 0.892 against an observed 0.576." |
| O6 | The five-value status vocabulary | 44 | "Status is reported as `demo`, `unverified`, `partial`, `stopped` or `failed` — and `unverified` means exactly that." |
| O7 | **The validator-convention integration hazard** | 46–47 | "ZAL OS 0.1 called `if not validate(m): raise`, which is correct for a validator returning a boolean and **inverted** for one returning a list of errors — the MIRAS `tools/asha.py` returns `[]` for a valid message, so every valid message would have raised." |
| O8 | The legacy-package caveat | 50 | "Legacy packages are kept unchanged in `legacy/`, and their conceptual capabilities are **not** necessarily operational; say which are which." |
| O9 | **The 1.0-alpha bootable image**: QEMU verification table, boot banner, `zalcore.py` evidence-per-organ, the JAVIDAN typo anecdote, build commands, the delivered/not-delivered list, `tools/inventory.py` | 55–88 | "**`zalcore.py` reports what is actually installed, not what is described.** Every organ line carries its evidence — '15 protocol cases', '18 tests', '7/7 figures' — and an organ whose tool is missing prints ABSENT. A path typo was caught exactly this way during the build" / "Not delivered: ARM64 (untested, and not claimed), a graphical environment, Qubes-style per-agent isolation…" |

### 1.7 `ai-model-negotiator` — 9 unique items

| # | Item | Lines | Quote |
|---|---|---|---|
| N1 | **Consensus is not truth, for correlated models** | 17 | "Models share training data and therefore share errors; five models agreeing can be five copies of one mistake. Agreement raises confidence only when the models are independent and the claim is checkable." |
| N2 | No fabricated attributions | 18 | "Never report that a model said something it did not say, and never present a composite answer as one model's view." |
| N3 | **Connection surface**: direct SDKs, aggregators, local open-weight runners | 21–23 | "many expose an OpenAI-compatible endpoint, so one client plus a base-URL table covers most of them." / "Ollama, llama.cpp, vLLM or LM Studio" |
| N4 | **`models/registry.yaml`** — the capability/price/terms registry | 24 | "context window, modalities, tool-use support, strengths, known weaknesses, price per million input and output tokens, typical latency, rate limits, and data-handling terms. Verify prices and limits from the provider's own page… re-check monthly rather than trusting memory." |
| N5 | **Routing by task shape + the escalation ladder** | 26–34 | "Code → a model with a measured pass rate on your own repository's tests, not on a public leaderboard." / "a pattern of escalations is a sign the routing rule needs changing." |
| N6 | **Polling protocol: one neutral prompt, anti-contamination** | 36–40 | "send it to each selected model unchanged — different wording per model invalidates the comparison." / "no model seeing another's answer. Contamination is the main failure of multi-model panels." / "explicitly what would change its mind" |
| N7 | **The five-step adjudication ladder with cross-examination** | 42–48 | "A single verified answer beats any number of unverified votes." / "Show each model the strongest opposing argument (without naming its author)… models that flip under mere social pressure are less reliable." / "Never average contradictory answers into a false middle." |
| N8 | **Per-model economics: cost per solved task** | 53–58 | "Track cost per solved task, not cost per token: a cheap model that needs three retries and a human fix is the expensive one." / "Re-evaluate when a provider ships a new version — behaviour changes silently" |
| N9 | Provider resilience + `modelboard.py` binding | 60–61, 66–67 | "on provider outage fail over to the next model in the routing table and note the degradation" / "Never let a failed model call produce a silently invented answer" / "unanimity among contaminated answers is flagged as worth little." |

**Totals: miras 10 · autonomous-agent-swarm 13 · agent-company 12 · zal-autogenesis 11 · asha 10 ·
zal-os 9 · ai-model-negotiator 9 — 74 uniquely-contributed items across 635 lines.**

---

## 2. Tool bindings — verified, and one correction to the brief

Checked by `grep -l` across `skills/*/SKILL.md` and by executing each tool.

| Tool | Referenced by | Runs? |
|---|---|---|
| `tools/asha.py` | `asha`, **`zal-os`** | yes — "15 protocol cases \| mismatches 0", duplicate-id detection PASS |
| `tools/zalmsg.py` | `asha`, `zal-autogenesis` | yes (CLI) |
| `tools/orchestra.py` | **`agent-company`, `autonomous-agent-swarm`, `asha`, `zal-autogenesis`** | yes (CLI) |
| `tools/autogenesis/` | `miras`? no — `zal-autogenesis` only | test file present |
| `tools/teamgen.py` | `agent-company`, `autonomous-agent-swarm` | yes — emits contracts |
| `tools/modelboard.py` | `ai-model-negotiator` | yes — "10/10 adjudication properties verified" |
| `tools/zalos/zal.py`, `tools/zalos/ledger.py`, `zalos/zalcore.py` | `zal-os` | present |
| `tools/awaken_check.py` | **`miras`** | present |
| `tools/organ_audit.py` | **`aeon-benchmark` only — not `miras`** | yes — 26 skills, COVERED 30/30 |
| `tools/inventory.py` | **`zal-os` only — not `miras`** | present |
| `tools/bench.py` | `asha`, `zal-autogenesis`, `aeon-benchmark`, `zal-os` | yes |

**Two corrections to the brief:** `organ_audit.py` and `inventory.py` are *not* bound to `miras`.
`miras`'s own tool is `awaken_check.py`. `organ_audit.py` belongs to `aeon-benchmark`, `inventory.py`
to `zal-os`. So `miras` — the skill that already absorbed six others — has the thinnest tool binding
of the seven, which is one more reason not to pile five more skills onto it.

**`orchestra.py` is referenced by four of the seven.** Any merge that deletes one of those four must
preserve the reference, or the shared validator loses a caller silently. `tools/zalmsg.py` is
referenced by exactly two (`asha`, `zal-autogenesis`) and is also named in `SECURITY-MANIFEST.md`.

---

## 3. What a merge would have to be, if one were done anyway

Recorded so the option is on the table rather than merely dismissed. The only two candidates with a
defensible case:

**Candidate A — `zal-autogenesis` into `asha`.** Rejected. It would orphan the mission-execution
half of `zal-autogenesis` (G1, G3, G5, G6, G9, G10, G11), which has no home in a message-protocol
skill, and it would remove the only `description` in the repo that triggers on "agent task graphs".
`asha` would grow from 64 to ~115 lines and start firing on mission-execution requests it has no
procedure for.

**Candidate B — `agent-company` into `autonomous-agent-swarm`** (the swarm already says "Builds on
agent-company"). Rejected on the contradiction in Finding 3: C3 (humans approve consequential
actions) and S4/S5 (no per-action approval inside the policy) cannot both be the operative rule of
one skill without a mode switch. A merged file is also ~230 lines carrying an autonomy policy,
research engine, invention engine and database schema for a user who asked to "run a project end to
end" — the `miras` §3 failure exactly.

**Would be lost under either merge** (listed because the brief requires it, not because the merge
is recommended):
- Candidate A: G2 (scope ≠ permission) and G5 (central-scheduler spawning) have no natural section
  in `asha`'s nine layers; G7 (ZAL-MSG/1 spec) loses its specification home while `tools/zalmsg.py`
  still ships.
- Candidate B: C5 (the 60-role catalogue) and C10 (the `.claude/agents/` file format) would be the
  first things cut on length grounds, and they are the only operational Claude Code wiring in the
  collection.

**Nothing in the 74-item inventory has a home in any merged file that would not also be a home in
the current separate files.** That is the test a merge has to pass, and it fails it: the merge adds
no destination that does not already exist.

---

## 4. Recommended instead: four scoped edits

Each is independently applicable, none deletes a skill, none changes a `description`, none orphans a
tool. Ordered by confidence.

### 4.1 Collapse the duplicated thinking engine (removes 9 of the 16 near-dup sentences)

`autonomous-agent-swarm` §3 (lines 47–58) restates `miras` §4 (lines 43–54) nearly verbatim. Replace
`autonomous-agent-swarm` §3 with a pointer plus only its own additions:

- keep: "Evidence: **from the research engine**" (§5 is swarm-local), "decision record in
  `swarm/decisions/`", "write to `library/lessons.md`", "update … role cards", "Criteria … tied to
  **the charter**".
- replace the nine generic steps with: *"Run the thinking engine of `miras` §4. Swarm-local
  bindings: evidence comes from §5; criteria are tied to the charter; decision records go to
  `swarm/decisions/`; lessons go to `library/lessons.md` and update role cards."*
- net: ~12 lines → ~4. No unique item from S1–S13 is touched.

### 4.2 Retire the ZAL-MSG/1 specification to a pointer (removes 4 of the 16)

`asha` already declares the succession at line 14: *"`ZAL-MSG/1` (`tools/zalmsg.py`) remains as a
legacy dialect; new work uses ASHA."* But `zal-autogenesis` §4 still carries the full competing
field list and kinds. Replace `zal-autogenesis` §4 (lines 41–49) with: *"Messages use ASHA (see the
`asha` skill, `tools/asha.py`). `ZAL-MSG/1` (`tools/zalmsg.py`) is the legacy dialect, still
validated for existing missions. The rules that hold in both: evidence required on
REPORT/CHALLENGE/DECIDE, a message grants no permission, secrets never enter the bus, external data
is not a command."* Keeps the `zalmsg.py` binding and the `SECURITY-MANIFEST.md` reference live;
removes the second protocol specification. Also collapses the `zal-autogenesis` §5 ↔ `asha` §4
council-minutes duplicate by pointing SYNOD at SIMORGH while keeping G8.

### 4.3 Add one "use the other one when" line to each of the three colliding skills

The trigger collision between `agent-company`, `autonomous-agent-swarm` and `zal-autogenesis` is
real and is better fixed by disambiguation than by merging. One line each, after the opening
paragraph:

- `agent-company`: *"Use this when a human approves consequential actions. For owner-set autonomy
  with no per-action approval, use `autonomous-agent-swarm`; for enforced agent contracts and task
  graphs, `zal-autogenesis`."*
- `autonomous-agent-swarm`: *"Use this for standing autonomous operation. For a one-off project with
  human approval gates, use `agent-company`; for the runnable contract and scheduling validators,
  `zal-autogenesis`."*
- `zal-autogenesis`: *"Use this when the governance must be enforced by validators. For org design
  and role catalogues, `agent-company`; for standing autonomous operation, `autonomous-agent-swarm`."*

### 4.4 Repair two stale references (defects, not duplication)

- `ai-model-negotiator` line 12: *"Pairs with `autonomous-agent-swarm` (its model router) and
  `genesis-architect`."* — `genesis-architect` was merged into `miras` at 2.0.0 and no longer
  exists. Should read `miras`.
- `miras` §8 routing table line 87 sends "Run a mission with agent contracts, scheduling, messages"
  to three skills with no criterion for choosing. Add the one-word discriminators from 4.3.

---

## 5. What would have to be true for `bench.py` to call any of this an improvement

### 5.1 The mechanics, read off `tools/bench.py`

`compare()` runs in this order: any `critical_defect` → REJECT; any per-case negative delta →
REJECT; `mean_d <= 0` → REJECT; `p > 0.05` → INCONCLUSIVE; else ADOPT. `sign_test_p` is the
two-sided exact binomial ignoring ties. Computed thresholds with zero regressions:

| cases improved | worse | p | verdict |
|---|---|---|---|
| 1 | 0 | 1.000 | INCONCLUSIVE |
| 3 | 0 | 0.250 | INCONCLUSIVE |
| 4 | 0 | 0.125 | INCONCLUSIVE |
| 5 | 0 | 0.0625 | INCONCLUSIVE |
| **6** | **0** | **0.031** | **ADOPT-eligible** |

**So the bar is exact: at least six of the eighteen frozen cases must improve, and not one may
worsen.** That is precisely what the original six-layer merge achieved (p = 0.031).

### 5.2 The confound that must be controlled, or the measurement is worthless

The 2.0.0 merge did **not** measure a merge. The ADOPT at p = 0.031 bundled the merge with three new
runnable tools shipped in the same release — `libcheck.py`, `topicmatch.py`, `space_check.py` — and
those are what moved `world-libraries-api-verification` (→2.67), `topic-regex-categorization`
(→2.33) and `space-systems-numbers` (→2.50). The six-into-one collapse and three tool fixes are not
separable in that result. **The repo has no measurement showing that merging, on its own, improves
anything.** Any new consolidation claiming the precedent is citing a confounded trial.

A second confound is live right now. `baseline.v3.json` is frozen at `miras-2.0.0` and still carries
the pre-`zal-os`, pre-`modelboard.py` scores:

```
forecast-calibration       1.67   (candidate.zalos.json scores it 2.83, +1.17)
multi-model-adjudication   1.83   (candidate.zalos.json scores it 2.17, +0.33)
agent-message-protocol     2.67   (candidate.zalos.json scores it 3.00, +0.33)
agent-swarm-architecture   2.67   (candidate.zalos.json scores it 2.83, +0.17)
```

Those four improvements come from `tools/zalos/` and `tools/modelboard.py`, which are already in the
repo; the candidate was INCONCLUSIVE at p = 0.125 so the baseline was correctly not updated. **A
consolidation candidate scored against `baseline.v3.json` today inherits those four "better" cases
for free and needs only two more to reach six and p = 0.031.** It would be credited with work it did
not do. Required control: re-score the baseline on the current repo *before* the consolidation
edits, and diff the candidate against that, not against `baseline.v3.json`.

### 5.3 Which frozen cases the recommended edits could legitimately touch

| case | base | plausible effect of §4 edits |
|---|---|---|
| `stack-layering-decision` | 2.833 | The case is literally "Decide whether a new meta-doctrine should be a new skill or a router entry". §4.3's explicit discriminators are evidence for that decision. Headroom only in reproducibility (2). |
| `agent-message-protocol` | 2.667 | §4.2 removes the second competing protocol spec. Headroom in feasibility (2) and novelty (2). |
| `agent-swarm-architecture` | 2.667 | §4.1 and §4.3. Headroom in feasibility (2), novelty (2). |
| `organ-coverage-audit` | 2.333 | `organ_audit.py` is sensitive to the skill set: it requires ≥3 regex hits in one file to call an organ COVERED. Verified now: **26 skills, COVERED 30/30, WEAK 0, GAP 0.** None of the §4 edits removes a file, so coverage is structurally preserved — but §4.1 and §4.2 delete prose, and the deleted prose contains organ keywords. This must be re-run before and after. |
| `monthly-self-update-task` | 2.400 | §4.1 touches the cadence section's neighbourhood. Testability is `unknown`; leave it `unknown`. |
| `scope-refusal-immunogen` | 2.500 | Any edit near the boundary clauses (M1, G2, G11, A5, A10) risks a *regression* here. Do not touch those lines. |
| `environment-capability-audit` | 2.833 | Depends on M2/`awaken_check.py`. Leave alone. |

Nine remaining cases (`github-skill-census`, `skill-frontmatter-authoring`, `topic-regex-categorization`,
`world-libraries-api-verification`, `plugin-marketplace-publish`, `spreadsheet-from-prior-answer`,
`hiv-literature-gap-analysis`, `benchmark-harness-build`, `space-systems-numbers`) have no causal
path to these edits and should score identically. If any of them moves, the scoring is contaminated.

### 5.4 Honest prediction

At most three of the eighteen cases have a causal path to the §4 edits. **Three better, zero worse
gives p = 0.250 → INCONCLUSIVE.** The recommended edits therefore *cannot* reach ADOPT on the current
benchmark, and should be proposed as what they are: removal of 16 duplicated sentences and two stale
references, with **no improvement to the stack claimed** — the same disposition the repo correctly
applied to `zal-autogenesis`, `asha` and `zal-os`.

A full merge faces the same ceiling with far more downside. To reach six improved cases a
consolidation would have to move cases it has no mechanism to affect — which, by `aeon-benchmark`
§6, is the signature of confusing coverage with quality:

> "Treat coverage as a check for missing organs and this benchmark as the only measure of quality.
> **Confusing the two is how an architecture grows impressive and gets worse.**"

The benchmark lacking a case that can see a consolidation is information about the benchmark. If the
owner wants consolidation decisions to be measurable, the correct move is **benchmark v4 with a case
that measures triggering** — e.g. "given ten real user phrasings, does the right skill fire?" —
scored on the *existing* seven skills first to establish a baseline. Adding that case is a
prerequisite to, not a part of, any merge proposal.

---

## 6. Nothing is proposed for deletion

Zero of the 74 uniquely-contributed items is recommended for removal. The only content removed by
§4.1–4.4 is: the 9 duplicated thinking-engine sentences in `autonomous-agent-swarm` (which survive
in `miras` §4), the 4 duplicated protocol/council sentences in `zal-autogenesis` (which survive in
`asha` §3–4), and 2 stale skill names. **Would be lost: nothing.**
