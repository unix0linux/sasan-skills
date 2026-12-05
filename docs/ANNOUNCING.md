# Announcing MIRAS — drafts, and the honest case for and against posting now

Written 2026-12-05. The repository is eight days old. In the last fourteen
days it has had **5 unique visitors**, 0 stars, 0 forks. The 198 "unique
cloners" GitHub reports are almost entirely our own agents, scheduled tasks
and CI; they are not people.

Nothing here is posted automatically. These are drafts for Sasan to post from
his own accounts, in his own voice, because an announcement written in
somebody else's name is the one kind of claim this project has no check for.

---

## First: the two things to fix before posting

**1. The repository description carries a stale number.** It says "28 test
suites"; there are 43. That is exactly the defect class this project spends
its time catching, sitting in the first sentence a stranger reads. It cannot
be changed from the agent environment (`Repository settings writes are not
permitted through this proxy`), so Sasan has to edit it on github.com:

> 26 expert agent skills for Claude · ۲۶ اسکیل تخصصی — every claim backed by a
> check you can run: 43 test suites, a mutation harness that puts 12 real
> defects back, a Debian 13 live ISO that boots in QEMU, Persian, reverse
> engineering, forecasting, ZK proofs, radio

**2. Topics.** Current topics miss the words people actually search. Suggested
set: `claude`, `claude-skills`, `claude-code`, `agent-skills`, `ai-agents`,
`anthropic`, `mcp`, `llm`, `mutation-testing`, `testing`, `reproducibility`,
`persian`, `farsi`, `debian`, `live-cd`, `reverse-engineering`, `osint`,
`superforecasting`.

---

## What is genuinely worth announcing, and what is not

Worth it, because each is checkable by a stranger in under a minute:

* 43 test suites that run from one command on a clean clone.
* `tools/mutate.py --check` — twelve defects this project really had, put back
  one at a time, each required to be caught. A suite that cannot fail proves
  nothing.
* `tools/claimcheck.py` — the numbers printed in the README and the skills are
  re-derived from the tools that produce them, so a stale figure fails the build.
* A Debian 13 live ISO that boots in QEMU and says so on the serial console.
* Seven defect classes, found by attacking our own verification tools, each
  written down with the counterexample that proved it.

**Not worth leading with, and the drafts below do not:** the graphical desktop
boots to a login prompt but is not verified to render anything; PR #4 is still
a zip file no tool in the repo can see; three PRs are open. A Show HN audience
finds all of that in ten minutes. Saying it first costs nothing and buys the
only thing that matters in that room.

---

## Where to post, in the order I would do it

1. **r/ClaudeAI** — the most direct audience, lowest risk, and the place where
   a skills collection is on-topic without any framing.
2. **Hacker News, Show HN** — only after the description is fixed. One shot;
   it does not repeat well.
3. **X / Mastodon** — low cost, low yield, but it is where Anthropic staff and
   the agent-tooling crowd actually read.
4. **The Anthropic Discord** — check the channel rules first; self-promotion is
   restricted in some channels.

Do not submit to the big "awesome-claude" lists yet. Measured on 2026-11-29:
one had 918 open PRs and **one** merge in its history; another's CONTRIBUTING
says it closes AI-prepared PRs and sub-10-star submissions. That is a week of
waiting for nothing.

---

## Draft 1 — Show HN

> **Show HN: MIRAS — 26 Claude agent skills where every published number is
> re-derived by a script**
>
> I built a collection of agent skills, then spent two days trying to prove my
> own claims wrong. Most of what I found was in the verification tools, not
> the skills.
>
> The rule is that no claim survives without a check someone else can run.
> `tools/claimcheck.py` re-derives the numbers in the README and the skills
> from the tools that produce them, so a stale figure fails the build.
> `tools/mutate.py` puts twelve defects the project really had back into the
> tree, one at a time, and requires the suite to catch each — because a suite
> that cannot fail proves nothing. One suite builds a Debian 13 live ISO and
> boots it in QEMU over a serial console.
>
> Seven defect classes came out of attacking the checkers themselves. My
> favourites: a tool that printed FAIL and exited 0, so the runner recorded it
> as a passing suite; a benchmark where a candidate could delete the cases it
> did badly on and turn REJECT into ADOPT; and a mutation that was scored
> "caught" because it had disabled the very detector meant to catch it.
>
> Honest about what is not done: the graphical desktop boots to a login prompt
> and is not verified to render anything, and one PR is still a zip file that
> none of the repo's own tools can read.
>
> https://github.com/unix0linux/sasan-skills

## Draft 2 — r/ClaudeAI

> **26 Claude skills, and a two-day audit that found seven defect classes in my
> own tests**
>
> I put together 26 agent skills (reverse engineering, Persian, forecasting, ZK
> proofs, antivirus, radio, deep-web research, a live Linux ISO builder) and
> then pointed the project's own rule at itself: no claim survives without a
> check someone else can run.
>
> That went badly, in the useful way. Among what fell:
>
> * three tools printed FAIL and exited 0, so the runner recorded them as
>   passing suites
> * the benchmark's "sign test" could never perform a sign test — an earlier
>   gate had already removed every case that would make it meaningful
> * four tests passed on mutated code because they asserted that a NAME
>   appeared in the source rather than that the behaviour held
> * a file shipped with a SyntaxError while the suite reported 32 passed, 0
>   failed, because it was excluded from the suite for needing QEMU
>
> All fixed, each with a test that fails on the old code. `./tools/run_all_tests.sh`
> is 43 suites from a clean clone, and `tools/mutate.py --check` puts twelve of
> those defects back to prove the suite still catches them.
>
> Not done: the KDE image boots to a login prompt but is not verified to render.
>
> https://github.com/unix0linux/sasan-skills

## Draft 3 — X / Mastodon

> 26 Claude agent skills, with one rule: no claim survives without a check
> someone else can run.
>
> So I pointed it at itself. Seven defect classes — in the checkers, not the
> skills. A tool that printed FAIL and exited 0. A benchmark a candidate could
> win by deleting its worst cases.
>
> 43 suites, one command.
> github.com/unix0linux/sasan-skills

## Draft 4 — Persian, for Iranian developer channels

> ۲۶ اسکیل تخصصی برای Claude، با یک قاعده: هیچ ادعایی بدون آزمونی که دیگری
> بتواند اجرا کند دوام نمی‌آورد.
>
> همان قاعده را به خودِ پروژه برگرداندم و هفت کلاس ایراد بیرون آمد — در خودِ
> ابزارهای راستی‌آزمایی، نه در اسکیل‌ها. ابزاری که FAIL چاپ می‌کرد و با کد ۰
> خارج می‌شد. محکی که نامزد می‌توانست با حذف بدترین پرونده‌هایش ببرد.
>
> یکی از اسکیل‌ها هم برای فارسی است، که تقریباً هیچ مجموعه‌ای پوشش نمی‌دهد.
>
> ۴۳ مجموعه آزمون، یک فرمان.
> github.com/unix0linux/sasan-skills

---

## What to expect

Most posts like this get a handful of upvotes and vanish; that is the normal
outcome and not a verdict on the work. The one thing that reliably does better
than the average is a specific, checkable, slightly uncomfortable claim — which
is why every draft above leads with the defects rather than the features, and
says what is unfinished before anyone else has to find it.
