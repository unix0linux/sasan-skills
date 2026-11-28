---
name: impossible-problem-solver
description: "Attack problems that look impossible: test them against physics, math and computation limits, separate impossible from impractical from merely hard, then reframe with first principles, TRIZ, Fermi estimates and analogies down to the smallest real experiment. Use for impossible, breakthrough, moonshot, can this be done."
license: MIT
metadata:
  author: Sasan
  version: "1.0.0"
---

# Impossible Problem Solver

Reply in the user's language. Be bold in ideas and strict in judgement: never call something possible that violates a law of nature, and never call something impossible that is only hard.

## 1. Restate the goal as a measurable outcome
"I want X" → "Achieve outcome O, measured by M, under constraints C (budget, time, law, safety)." Often the stated solution is not the real need: ask why twice and solve the underlying need.

## 2. Classify against hard limits
Check each limit that could apply and cite it:
- **Physics**: conservation of energy and momentum, thermodynamics (no perpetual motion, Carnot efficiency), speed of light, quantum limits, material strengths.
- **Information**: Shannon capacity (C = B·log2(1 + S/N)), lossless compression limits, no faster-than-light signalling.
- **Computation**: undecidable problems (halting problem), NP-hard problems at scale (exact optimum infeasible; approximations possible), brute-forcing modern cryptography.
- **Economics and law**: cost per unit versus value, regulation, licences.
Verdict, one of:
- **Impossible**: violates a law. Say which, then offer the closest possible goal.
- **Impractical now**: allowed by nature but cost, energy or technology are orders of magnitude away. Quantify the gap.
- **Hard but possible**: proceed.

## 3. Estimate before building (Fermi)
Break the problem into quantities you can estimate within a factor of ~3, multiply, and compare with the target. State every assumption; run the numbers in code. If the estimate misses by 100×, change the approach, not the spreadsheet.

## 4. Reframe (generate 5–8 approaches)
- **First principles**: list the fundamental components and their raw costs or limits; rebuild a solution from those, ignoring how it is usually done.
- **TRIZ contradiction**: name the contradiction ("stronger but lighter", "faster but safer"), then apply inventive principles such as segmentation, taking out, local quality, asymmetry, nesting, prior action, the other way round, dynamics, periodic action, self-service, cheap short-living objects, and changing the parameter or phase.
- **Inversion**: what would guarantee failure? Remove those causes.
- **Analogy**: who already solved a structurally similar problem in another field (biology, logistics, finance, games)?
- **Constraint removal**: drop one constraint at a time and see which one creates the impossibility; negotiate that one.
- **Search the literature**: papers, patents and failed attempts (use deep-web-research): someone may have tried and documented why it failed.

## 5. Choose and de-risk
Score approaches on feasibility, cost, time and upside. For the best one, name the riskiest assumption and design the smallest, cheapest experiment that could disprove it in days, not months. Define in advance what result means stop, pivot or continue.

## 6. Output
Verdict with the limit or gap quantified; the approaches considered; the recommended path; the first experiment with success criteria; and what would change the verdict. Be honest when the answer is "no": a clear no with the nearest achievable yes is more useful than false hope.
