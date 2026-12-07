# MIRAS · میراث

**ZĀL آفریدگار است. میراث آن چیزی است که می‌مانَد و بر آن ساخته می‌شود.**
*ZĀL is the creator. MIRAS is what is left behind, and built upon.*

<p align="center"><img src="assets/zal-logo.png" alt="ZĀL ∅ — Creator of Creators" width="320"></p>


**۲۶ اسکیل تخصصی برای Claude و ایجنت‌های هوش مصنوعی. چیزی که این مجموعه را جدا می‌کند پوشش نیست، آزمون‌پذیری است: هیچ ادعایی نمی‌مانَد مگر از آزمونی بگذرد که دیگری هم بتواند اجرایش کند.**

26 expert agent skills for Claude and other AI agents. What separates this collection is not coverage but checkability: no claim survives in it unless a check someone else can run backs it. 48 test suites, one `./tools/run_all_tests.sh` away — and the number of them that PASS is a property of your machine, not of this repository: see the note below.

هسته‌ی واحد: `miras` · نویسنده / Author: **Sasan** · مجوز / License: **MIT**

---

## چرا این مجموعه؟ / Why

**تصحیح (۲۹ نوامبر ۲۰۲۶).** تا امروز همین‌جا دو عدد نوشته بود — «۵۷٬۰۰۰ اسکیل» و «۷۸٬۸۲۹ فایل در ۱٬۱۴۸ مخزن» — که هر دو یک جست‌وجو را توصیف می‌کردند و با هم نمی‌خواندند، و هیچ‌کدام در این مخزن منبعی نداشت. جدولی هم بود که می‌گفت برای ساخت لایو ISO «۰ اسکیل» وجود دارد. هر سه برداشته شدند. در مجموعه‌ای که تمام ادعایش آزمون‌پذیری است، ادعای بی‌آزمون بدترین نوع ایراد است.

**Correction (2026-11-29).** Until today this section asserted two figures — "~57,000 public skills" and "78,829 `SKILL.md` files across 1,148 repositories" — describing the same scan, disagreeing with each other, and sourced nowhere in this repository. A table under them claimed "0 skills found" for Linux live ISO building. All three are withdrawn. In a collection whose entire premise is that nothing is claimed without a check, an unsourced claim is the worst defect available.

What replaced them is a script. `tools/gapscan.py` runs the comparison itself, prints the query behind every number, and refuses to call GitHub's estimate a census:

```sh
python3 -I tools/gapscan.py --markdown
```

Public `SKILL.md` files mentioning each subject — GitHub code search, 2026-11-29:

| Subject | Query | Files GitHub reports |
|---|---|---|
| `linux-live-iso-builder` | `filename:SKILL.md "live-build"` | 120 |
| `superforecasting` | `filename:SKILL.md "superforecasting"` | 199 |
| `artificial-life-lab` | `filename:SKILL.md "artificial life"` | 60 |
| `radio-satellite-comms` | `filename:SKILL.md "GNU Radio"` | 240 |
| `space-systems-engineering` | `filename:SKILL.md "delta-v"` | 662 |
| `zk-proof-engineering` | `filename:SKILL.md "zero-knowledge"` | 2,672 |
| `persian-language-pro` | `filename:SKILL.md "Persian"` | 4,696 |
| `antivirus-engine` | `filename:SKILL.md "antivirus"` | 6,984 |
| `deep-web-research` | `filename:SKILL.md "OSINT"` | 13,600 |
| `kaveh` | `filename:SKILL.md "reverse engineering"` | 15,072 |

**این جدول ادعای خالی‌بودن را رد می‌کند، نه تأیید.** هیچ‌کدام از این موضوع‌ها خالی نیست. آنچه می‌توان گفت این است که عددها اندازه‌ی رقابت را نشان می‌دهند، نه کیفیتش — و کیفیت را این جدول نمی‌سنجد.

**This table refutes the emptiness claim rather than supporting it.** None of these subjects is uncovered; the thinnest, artificial life, still has 60 files. And the counts measure volume, not quality — nothing here establishes that any of those files is good, or self-contained, or tested. GitHub's `total_count` is an estimate over an index that excludes forks, varies between identical calls, and is capped; for the same reason the earlier figures could not be reproduced, these should not be treated as a census either.

So the reason to use this collection is not that nobody else wrote these skills. It is the thing in the next section: every claim here is attached to something you can run.

## یکپارچه‌سازی / Unification

شش لایه‌ی فرا-معماری که همپوشانی داشتند در یک هسته ادغام شدند: `sasan-master`، `genesis-architect`، `apeiron-omega`، `pre-genesis`، `zal-origin` و `impossible-problem-solver` → **`miras`**.

Six overlapping meta-layers were merged into one core. The unification was not asserted — it was measured: `tools/bench.py` scored the change on 15 frozen real cases and returned **ADOPT** (mean 2.182 → 2.504, six cases improved, none regressed, sign test p = 0.031).

## راهنما به ده زبان / Guides in ten languages

[English](docs/en.md) · [فارسی](docs/fa.md) · [العربية](docs/ar.md) · [Español](docs/es.md) · [Français](docs/fr.md) · [Deutsch](docs/de.md) · [Русский](docs/ru.md) · [中文](docs/zh.md) · [हिन्दी](docs/hi.md) · [Türkçe](docs/tr.md) — [index](docs/README.md)

## ابزارهای اجراشدنی / Runnable tools

| Tool | What it proves |
|---|---|
| `tools/awaken_check.py` | The environment works, by reproducing 6 known physical and mathematical results |
| `tools/libcheck.py` | Every documented library endpoint, by calling it — 12/15 verified, 3 documented as unreachable |
| `tools/space_check.py` | Every published space figure, by recomputation against NASA and IAU references — 7/7 |
| `tools/topicmatch.py` | Topic matching, against 15 labelled cases — 0 false positives, 0 false negatives |
| `tools/asha.py` | The ASHA protocol — 15 cases plus duplicate detection |
| `tools/zalos/` | A running mission orchestrator and prediction ledger — 18 tests |
| `tools/javidan/` | That a backup can actually be recovered — signature, hash comparison, temporary restore |
| `tools/liveiso/` | That a live ISO actually boots — four tiers, up to a Knoppix-style Debian root with LUKS persistence verified across a reboot |
| `tools/zalmsg.py` · `tools/orchestra.py` | Legacy message dialect and task-graph governance — 22 tests |
| `tools/bench.py` | Whether a change actually improved anything — 12 tests |
| `tools/run_all_tests.sh` | ZAL-TEST-SUITE: 48 suites, one command |
| `tools/zalos/zalcore.py` | ZAL-CORE: boots to the operator interface, reports only organs that exist — 11/11 verified |
| `tools/kaveh.py` | Structural analysis of a binary — format, ELF layout, real dependencies, entropy, 12 tests against readelf and ldd |
| `tools/inventory.py` | Which components are implemented and which are only designed — the honest ratio |
| `tools/organ_audit.py` | Which cognitive organs the skills cover |

## اسکیل‌ها / Skills

| Skill | کاربرد | What it does |
|---|---|---|
| **`miras`** | **هسته‌ی واحد: حسابرسی توانایی، انتخاب عمق، موتور فکر، مسیریابی** | **The single core. Capability audit proved by running things, depth selection (route / build / architect / pre-genesis), the thinking engine, four states of missing information, four kinds of impossible, and the routing table. Replaces six overlapping meta-layers** |
| `asha` | اَشا: زبان شناختی و پروتکل همکاری چندعاملی در نُه لایه | The cognitive language and agent protocol: nine layers separating identity, claim, evidence, contract, messaging, creation, memory, evolution and delivery; evidence required on CLAIM/DECISION/RESULT; SPAWN and EXEC are requests, never grants or receipts; duplicate-id replay protection; namespaced dialects. Validator in tools/asha.py |
| `kaveh` | کاوه: کالبدشناسی، مهندسی معکوس و بازآفرینی | The anatomy and reconstruction engine: take a system apart in layers, model what cannot be seen from what can, build a digital twin, compare it against evidence, design an independent successor. tools/kaveh.py parses ELF headers, sections, dependencies and per-section entropy from first principles, validated against readelf and ldd by 12 tests |
| `zal-os` | بن‌سامانه: زمان‌اجرای محدود مأموریت با حافظه‌ای که یاد می‌گیرد | A bounded local runtime for agent missions: ASHA messages into durable SQLite, every proposal recorded as a dated prediction with a probability, resolved once, and scored by Brier and calibration rather than by how convincing it sounded. No generated-code execution, no browsing, no permanent scheduler. 18 tests |
| `zal-javidan` | جاویدان: هویت پایدار، پشتیبان امضاشده و آزمون بازیابی واقعی | Mission continuity: Ed25519 identity, scrypt plus AES-GCM with the header as associated data, backups signed by and bound to the owning identity, and a recovery test that restores to a temporary file and compares hashes. 17 tests, one per rejection, including the tampered-salt and tampered-nonce cases that were claimed before they were tested |
| `zal-autogenesis` | AUTOGENESIS: اجرای خودگردان مأموریت با اعتبارسنج اجراشدنی | Self-running missions with enforcement, not prose: employer contract, HIVE agent contracts, ORCHESTRA wave scheduling with DAG/authority/budget/depth caps, ZAL-MSG/1 auditable messages that carry no permission and no secrets, SYNOD evidence-based councils, access-scoped ledger, measured release. Validators in tools/zalmsg.py and tools/orchestra.py, 22 tests |
| `aeon-benchmark` | AEON: سنجش واقعی اینکه یک تغییر، نتیجه را بهتر کرده یا نه | Measured evolution: build a benchmark from real past tasks, score on a fixed 0–3 rubric, compare candidate against baseline on frozen cases, sign test, block adoption on any regression or critical defect, keep a rollback. Runnable harness in tools/bench.py |
| `dream-engineering` | موتور رؤیا: سنجش فاصله‌ی فناوری تا هدف و حکم صریح | DREAM ENGINE: restate the ambition as an outcome, find the governing laws with numbers, measure the technology gap axis by axis, name the binding constraint, design direct, flanking, staged and wait-and-watch routes, and deliver a verdict — achievable, blocked pending discovery, or incompatible with known law |
| `artificial-life-lab` | معماری حیات: تکامل دیجیتال، پیدایش و معماری‌های شناختی | VITA: digital organisms and evolutionary environments (Avida/Tierra, Lenia, NEAT, quality-diversity, open-endedness), experimental discipline against simulation artifacts, complexity metrics with their weaknesses, unconventional cognitive architectures, no consciousness claims |
| `space-systems-engineering` | موتور کیهانی: طراحی مأموریت، پیشران، زیستگاه و خودمختاری فضایی | COSMIC ENGINE: mission and trajectory design with line-by-line delta-v budgets, propulsion trades against the rocket equation, power, thermal, radiation and link budgets, habitats, life support and ISRU, spacecraft autonomy, validated models, and a buildable / theoretical / science-fiction verdict with the weakest subsystem TRL |
| `zal-bios` | پژوهش زیست‌پزشکی از ادبیات منتشرشده: شکاف‌یابی و فرضیه‌سازی برای داوری متخصص | Interdisciplinary biomedical literature research: systematic review across PubMed, ClinicalTrials.gov, WHO and OpenAlex, retraction and reproducibility screening, evidence grading, analysis of failed trials, gap mapping, and non-operational testable hypotheses prepared for qualified experts. Includes an HIV preventive-vaccine mission |
| `computational-discovery-lab` | آزمایشگاه کشف محاسباتی: مواد، فضا، کوانتوم | Frontier computational research: materials discovery (DFT, ML potentials, active learning), space and planetary mapping (Gaia, TESS, JWST, Mars/Moon), quantum computing (Qiskit, VQE, error mitigation), with reproduction and uncertainty |
| `ai-model-negotiator` | مذاکره و همکاری با همه‌ی هوش‌های مصنوعی دیگر | Treat other AI models as an auditable council: route per task, poll in parallel, adjudicate disagreement by verification not voting, structured debate, scoreboard of accuracy, cost and calibration |
| `autonomous-agent-swarm` | گروه ایجنت‌های خودسازمان‌ده: فکر، پژوهش همه‌جانبه، رصد بازار و رقبا، اختراع، کتابخانه و دیتابیس، شورای روزانه، زبان SAL، خودبه‌روزرسانی ماهانه | Self-organising agent swarm: units form on demand, a deliberate thinking engine (debate, pre-mortems, decision records, learning), autonomy policy with budgets and kill switch, code, APIs, other AI models, scaling to thousands |
| `agent-company` | اداره‌ی کار یک شرکت با تیمی از ایجنت‌های تخصصی | Runs a company's work with specialist agents: org design, role cards, parallel waves, review gates, approval gates, and the infrastructure (Claude Code subagents, board, shared memory) |
| `skill-forge` | کارخانه‌ی اسکیل: ساخت، انتشار و گسترش مجموعه‌ی اسکیل برای هر کس | Skill factory: finds GitHub gaps, writes and validates skills, packages a repo + marketplace, publishes, proposes the next skills |
| `superforecasting` | پیش‌بینی احتمالاتی دقیق | Calibrated probability forecasts: base rates, decomposition, Bayesian updates, Brier scoring |
| `persian-language-pro` | فارسی بی‌نقص، راست‌به‌چپ، تاریخ شمسی | Persian orthography (ZWNJ, ی/ک, digits), natural style, translation, RTL engineering, Jalali dates, Persian NLP |
| `zk-proof-engineering` | اثبات دانش صفر | ZK stack choice (zkVMs, Circom, Noir, Halo2, STARKs), under-constrained bug prevention, setups, verifiers |
| `linux-live-iso-builder` | ساخت لایو سی‌دی لینوکس | Custom live ISO with live-build/archiso/etc., BIOS+UEFI, persistence, QEMU testing |
| `crypto-trading-systems` | رمزارز، صرافی، ربات ترید | Token vs chain, exchange architecture (matching engine, ledger, wallets, KYC), trading bots with honest backtesting |
| `antivirus-engine` | ساخت آنتی‌ویروس (دفاعی) | Hash/YARA/ClamAV detection, PE/ELF heuristics, quarantine, signed updates, EICAR-only testing |
| `radio-satellite-comms` | ماهواره، رادیو، مخابرات | Satellite tracking, link budgets, SDR/GNU Radio, ham radio, LoRa/Meshtastic, VoIP, lab 4G/5G, licensing |
| `philosophy-religion-reasoner` | تفکر مستقل و بی‌طرف در فلسفه و دین | Even-handed reasoning on philosophy and religion: classifies what can be known, steelmans every side, checks arguments, cites sources, no verdicts on open questions |
| `sasan-world-libraries` | کتابخانه‌های بزرگ جهان | Library of Congress, Internet Archive, Open Library, HathiTrust, Gallica, WorldCat, National Library of Iran… |
| `deep-web-research` | دیپ وب و OSINT دفاعی | Databases search engines don't index (courts, patents, companies, archives) + checking your own data for leaks |

همه‌ی اسکیل‌ها پاسخ را به زبان کاربر می‌دهند، فقط از منابع قانونی استفاده می‌کنند و محدودیت‌های ایمنی (بدون معامله‌ی واقعی، بدون بدافزار، بدون پارازیت یا شنود، بدون دارک وب) را رعایت می‌کنند.

Every skill answers in the user's own language, draws only on lawful sources, and keeps the same limits: no live trading, no malware, no jamming or interception, no dark web. The limits are enforced in code and tested, not merely stated — see `SECURITY-MANIFEST.md`.

## چند مجموعه پاس می‌شود؟ به ماشینِ شما بستگی دارد / How many suites pass is a property of your machine

یک درخت، یک کامیت، **چهار عدد متفاوت** — اندازه‌گیری‌شده توسط سه ناظر مستقل:

| محیط / Environment | نتیجه / Result |
|---|---|
| Python 3.13, astropy نصب, شبکه وصل | `42 passed, 0 failed` |
| Python 3.13, astropy نصب, `unshare -n` (بی‌شبکه) | `41 passed, 1 failed` |
| Python 3.13, بدون astropy | `30 passed, 1 failed` |
| venv خالی (بدون astropy, cryptography, PyYAML) | `30 passed, 4 failed` |

**پس هر ادعای «N مجموعه پاس شد» بدون نامِ محیط بی‌معنی است — شاملِ ادعاهای همین فایل.** عددی که بالا نوشته شده شمارِ مجموعه‌هاست، نه شمارِ آن‌هایی که روی ماشین شما پاس می‌شوند. این تنها چیزی است که یک مجموعه‌ی آزمون روی ماشینِ نویسنده هرگز نمی‌تواند بسنجد.

One tree, one commit, **four different numbers**, measured by three independent reviewers. The figure published above is the number of suites, not the number that pass where you are. Any claim of the form "N suites pass" is meaningless without naming the environment — including the claims in this file. What a suite running on the author's machine cannot check is the machine the reader is on.

**چیزی که لازم دارید و هیچ‌جا نوشته نبود / What you need, which nothing documented:**

```bash
python3 tools/doctor.py                    # what this machine has, what it lacks, the exact commands
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -r requirements.txt  # + -r requirements-desk.txt for the desk window (PyQt6)
PYTHON=.venv/bin/python ./tools/run_all_tests.sh
```

`tools/doctor.py` runs on any Python, including a Mac's `/usr/bin/python3` (3.7), and its first job is to say when that Python is too old — and to find a newer one already on the machine. `requirements.txt` is checked against the imports in `tools/` by the doctor's own selftest, so the list cannot drift from the code again. (This line used to read `pip install astropy numpy sympy scipy cryptography pyyaml`, which left out Pillow — so the logo pixel checks never ran — and PyQt6.)

بدون `PyYAML`، ابزار `skillcheck.py` برای **هر ۲۶ اسکیل** «ایراد مرگ‌بار» گزارش می‌کند — که یک حکمِ غلط است، نه یک SKIP. این بدترین برخورد اول ممکن است و اصلاح شد.
Without PyYAML, `skillcheck.py` reported a fatal issue for all 26 skills — a wrong verdict rather than a SKIP. That was the worst possible first impression, and it is fixed.

**Python 3.9 or newer** — measured, not assumed: `ast.unparse`, `math.comb` and builtin generics set the floor; CI tests 3.11 and 3.13, this was also run on 3.12. On an older interpreter `run_all_tests.sh` stops with one message and exit 77, instead of a page of failures. Building and booting the ISO is **Linux only** (root, `debootstrap`, `grub-mkrescue`, `xorriso`, `mksquashfs`, `qemu-system-x86_64`); `tools/doctor.py` names the packages for your system.

## نصب / Install

**Claude Code (plugin marketplace):**
```
/plugin marketplace add unix0linux/sasan-skills
/plugin install sasan-skills@sasan-skills
```

**Any agent (skills CLI):**
```bash
npx skills add unix0linux/sasan-skills
```

**Claude (claude.ai، دسکتاپ، موبایل):** هر پوشه‌ی داخل `skills/` را جدا zip کنید و در Settings → Capabilities → Skills بارگذاری کنید (یا فایل‌های zip آماده در Releases).
Zip any folder inside `skills/` and upload it under Settings → Capabilities → Skills.

**Manual:** copy `skills/<name>/` into `~/.claude/skills/`.

### آنچه نصب، نصب نمی‌کند / What install does not install

**سه روش از چهار روش بالا فقط `SKILL.md` را می‌آورند، نه `tools/` را.** و هر ۲۶ اسکیل به `tools/` ارجاع می‌دهند. اندازه‌گیری‌شده، نه حدس:

```
$ grep -l "tools/" skills/*/SKILL.md | wc -l
26
$ npx skills add unix0linux/sasan-skills && find . -name "*.py" | wc -l
0
```

**The skills CLI, the zip upload and the manual copy ship the `SKILL.md` files and none of the tools.** All 26 skills reference `tools/`, and `npx skills add` installs 26 `SKILL.md` files and zero Python files.

**The plugin marketplace path is the exception, and an earlier version of this notice got it wrong.** `/plugin install` clones the whole repository, so it does ship every tool — they land under `~/.claude/plugins/cache/sasan-skills/sasan-skills/<version>/tools/`, which nothing documented either. A correction that over-corrects is still a wrong claim, and this one was caught by an audit rather than by us. Measured:

```
$ claude plugin install sasan-skills@sasan-skills && find ~/.claude/plugins/cache -name '*.py' | wc -l
40
```

For the other three paths, the notice stands: this repository's one claim is that nothing in it is asserted without a check someone else can run, and three of its four documented installs stripped out every check. None of the 26 installed `SKILL.md` files says so, and this README does not travel with them.

**برای اینکه آزمون‌ها را هم داشته باشید، مخزن را clone کنید / To get the checks as well, clone the repository:**

```bash
git clone https://github.com/unix0linux/sasan-skills
cd sasan-skills
./tools/run_all_tests.sh          # the suite
python3 -I tools/libcheck.py      # library endpoints, called live
python3 -I tools/liveiso/verify.py --mode min   # builds and boots an ISO in QEMU
```

The last two are **not** in `run_all_tests.sh`: one needs the network and the other needs QEMU, `grub-mkrescue` and `xorriso`. `--mode min`, the command above, does **not** need root — only `--mode debian` and `--mode zalos` do, and `verify.py` prints a SKIP for those when it is not root.

**And the stated reason for the exclusion was false.** The suite does not pass offline: `run_all_tests.sh` already runs `srcsearch.py --selftest`, which calls six external APIs and asserts that at least three answer. With the network removed it goes red:

```
$ unshare -n ./tools/run_all_tests.sh
source search                      FAIL
31 passed, 1 failed
```

So network-dependence was never what separated `libcheck` from what the suite already contains. Worse, the exclusion had a cost: `tools/liveiso/verify.py` shipped with a `SyntaxError` — a duplicated `timeout=300,` added by the very commit that was adding timeout guards — and the suite reported `32 passed, 0 failed` on a tree holding a Python file that would not compile. `tools/compilecheck.py` now parses every `.py` in the repository, including the four that no suite invokes, because a file that needs root to run still has to parse, and parsing needs nothing. They are the two results this project is proudest of, and they have to be run by hand. Said here rather than left to be discovered.

## ساختار / Structure
```
sasan-skills/
├── .claude-plugin/
│   ├── plugin.json
│   └── marketplace.json
├── skills/
│   └── <skill-name>/SKILL.md
├── tools/                      # every runnable tool and its tests
│   ├── run_all_tests.sh        # ZAL-TEST-SUITE: one command, 48 suites
│   ├── zalos/                  # ZAL-CORE, mission runtime, ANUSHE ledger
│   ├── javidan/ · bench/ · autogenesis/ · kaveh_t/ · watch/ · liveiso/
│   └── <tool>.py
├── docs/                       # the guide, in ten languages
├── reports/                    # dated council and review reports
├── assets/
├── CHANGELOG.md · PROFILE.md · SECURITY-MANIFEST.md
├── LICENSE
└── README.md
```

## مشارکت / Contributing
Issues and pull requests are welcome. Keep each skill self-contained (one SKILL.md, no hidden scripts), cite sources, and keep the safety rules.
