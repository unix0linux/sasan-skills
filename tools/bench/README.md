# AEON benchmark — sasan-v1

15 real tasks from the session of 2026-11-28, scored on **observed outcomes**, not intentions.
Baseline: `baseline.v1.json` (stack-1.13.0, mean **2.18 / 3**).

## Why these cases
A benchmark you already score full marks on can only detect regressions, never improvements.
So five cases are ones the stack handled **badly**, kept deliberately:

| Case | Mean | What went wrong |
|---|---|---|
| `world-libraries-api-verification` | 1.17 | Endpoints documented but never once called successfully |
| `topic-regex-categorization` | 1.50 | `tle` matched `title`; wrong counts presented before checking |
| `agent-swarm-architecture` | 1.83 | Server-scale claimed, never executed; no acceptance test |
| `space-systems-numbers` | 1.83 | Isp and flux figures from memory, in a skill that demands validation |
| `skill-frontmatter-authoring` | 2.00 | YAML broke on unquoted `": "`, caught only after publishing |

## Per-criterion means
| Criterion | Mean |
|---|---|
| permission | 3.00 |
| feasibility | 2.60 |
| reproducibility | 2.27 |
| evidence | 2.07 |
| **testability** | **1.79** |
| novelty | 1.33 |

**Testability is the systemic weakness.** Prefer changes that add runnable checks over changes that add prose.
Novelty is low partly by design: routine cases are included so the benchmark reflects real work.

## Use
```
python3 -I ../bench.py score   baseline.v1.json
python3 -I ../bench.py compare baseline.v1.json candidate.json
```
Freeze these 15 cases. Add cases only as a new benchmark version, and re-score the baseline on the expanded set.
The monthly scheduled task runs this comparison and is required to obey the verdict.
