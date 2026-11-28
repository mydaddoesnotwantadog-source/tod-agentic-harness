# Case study: where Tod came from

Tod grew out of three weeks of building one app, 2026-11-06 to 2026-11-28. This page covers that run as a whole: what the constraints were, how the harness grew, what each check caught, and what was dropped. The numbers were measured from the app's repository, and the table at the end says how each was counted. Costs are list prices from the session meter. The owner was on a flat plan, so these figures show how much each part used, not what was billed.

## 1. The project and the constraint

The app is a rally pacenote web app: it runs on a phone and reads each corner's pace note aloud before the driver reaches it.

The constraints that shaped Tod:

- **One owner, one Claude plan.** No paid services beyond the plan. Every check had to justify its usage, and the owner was often away or asleep while work ran.
- **Free hosting with a daily deploy cap.** The app ran on Vercel's free plan, capped at 100 deploys a day. Side-branch preview deploys hit that cap on the first day. After that only the ship branch deployed, and a push changing no app files skipped the build.
- **A real-time path where wrong means unsafe.** A call that comes late, drops a warning or overlaps another call is a safety problem at speed. It can also pass every unit and end-to-end test. The first risky step's three critical-path regressions all came through green tests.
- **Pre-launch.** The owner was the only user, so there was no legacy-data support, and anything broken by old data could be deleted.

## 2. How the harness grew

| Date | What was added, and the reason |
|---|---|
| 11-06 | The first night of the first risky step took about 8 hours where 2 to 3 would have done. Audits re-asked the same owner question three times, and each round re-ran the full sweeps. Fixes: no audit loops, owner questions leave the loop, quick rigs in the middle, full rigs once. Compare against the shipped version right after every build. |
| 11-06 | Scripted workflows, one per phase, after a container restart killed a workflow mid-review. Independent tracks moved to child sessions on their own machines (`<Job>Tod`) after one 4-core machine had run everything. |
| 11-07 | The lane loop: a check at every wake-up, an hourly heartbeat as the fallback, and "never end a turn with work still to do". The handoff is rewritten at every boundary, never patched, and a pre-commit hook checks it against git. |
| 11-07 | The harness change log, self-test and heal. A protected core changes only while the owner watches. The second vendor's CLI became attended-only after its terms were read, and the pre-ship review fell back to Claude Fable. |
| 11-08 | The tripwire split: each helper runs its own Sonnet tripwire on its diff, and Tod runs one on later fix commits. The third-model tripwire and its calls page were dropped. |
| 11-13 | ETAs came off the live page. Progress is shown as roadmap steps done. |
| 11-14 to 11-16 | A day's retrospective: 8 releases took 11 gates and 11 pre-ship reviews. 6 of the 11 reviews changed or held a release, and the reviews found 7 serious defects in code that would ship switched on, none flagged first by a builder's reviewer or the tripwire. Early Fable branch reviews were costed against the re-checks they would save, and rejected. |
| 11-19 | The owner's audit of the guardrails. It led to verification tiers (fast path, standard path, full guardrail with triggers) and `tier.py`. Duplicate ship-diff tripwires were dropped. |
| 11-20 | The quiet pause: a heartbeat with nothing running pauses itself until the owner's next message. |
| 11-25 | The owner paused development. The last release had shipped on 11-24; a later candidate was gated and held. |

## 3. The numbers

All counts as of 2026-11-27.

### Ships and helpers

| Measure | Value |
|---|---|
| Release commits on the ship branch, 11-06 to 11-24 | 55 in 19 days (53 distinct versions) |
| First and last release in the window | the first release in the window on 2026-11-06; the last release on 2026-11-24; the last candidate was gated and held |
| Days with at least one release | 11; the busiest was 11-07, with 10 |
| Helper briefs | 286 |
| Helper reports | 301 |
| Distinct helper names across briefs and reports | 328 |
| Helper session cost, list price (n = 203 helpers with a cost recorded) | median $5.96; middle half $3.75 to $10.00; range $1.13 to $56.77; sum $1,655 |

Most helper costs are the session's total meter reading. A helper that ran several fix rounds in one session is counted once, at its largest recorded figure. Cost per ship could not be measured: the logs record no per-ship figure.

### Second opinions

| Measure | Value |
|---|---|
| Tripwire runs logged, 11-07 to 11-25 | 394 |
| Runs with no leads (result starts `NONE`) | 189 |
| Runs with at least one lead | 205 |
| Runs whose result records a fix ("fixed") | 111 (a lower bound: some fixes are logged elsewhere) |
| Runs that report a major or blocker found | 26 (50 mention the word, most of them as "no blocker or major") |
| Red-team ledger rows, 11-05 to 11-25 | 93 |
| Rows for the second-vendor large model (CLI calls, then prompts pasted by hand) | 27 (13 by CLI, 14 by hand) |
| Rows for the second vendor's small model (the dropped cheap tripwire) | 13 |
| Rows for Claude Fable as the pre-ship reviewer | 52 |
| Rows for Claude Opus reviewers in the same role | 1 |

### The harness's own record

| Measure | Value |
|---|---|
| Harness change-log entries, 11-07 to 11-25 | 946 |
| `begin` (a logged change to the harness) | 816, of which 27 carry the owner's recorded approval for a core change |
| `good` (a self-test pass recorded as the last good state) | 129 |
| `undo` (a self-heal reverting a change) | 1 |
| Retro-log lines, 11-06 to 11-25 | 229; 74 of them on 11-07 |

### The guardrail audit (2026-11-19)

These figures come from the audit's records as written in the project instructions, not from a recount.

| Check | What the audit recorded |
|---|---|
| Scope | 247 tripwire rows; 81 builder reports from 11-13 to 11-19 |
| Independent reviewer, patches of 40 app lines or fewer | a real defect in 11 of 12 single-caller fixes, and in 19 of 27 shared, layout, switch or e2e patches |
| Layout probe | layout regressions in 10 of 13 layout patches; the tripwire found none in 7 small ones |
| Accessibility pass | real catches in 10 of 17 new-UI patches and 2 of 13 layout patches; 0 of 6 logic-only or wording-only |
| Helper tripwire, small critical-path runs behind a switch | real fixes in 23 of 59 runs (41 fixes); the most common catch was a test that couldn't fail |
| Tod's tripwire on fix commits after the helper's own run | a fix in 4 of 23 runs (3 majors) |
| Tripwire on whole ship diffs | 0 real defects in 7 |
| Tripwire on release commits | 0 leads in 9 |
| Fast path (no reviewer) | 3 patches, 0 reviewer catches |
| Cost | reviewer about $1.20 to $3.40 a run; tripwire about $0.37 and a minute a run |

## 4. What each check caught

**Comparison against the shipped version.** It drives the old and new trees through the real drive loop with the same roads, sensor streams, voices and flying starts. With every new switch off, the two must match exactly. In the first risky step, unit and end-to-end tests stayed green through three critical-path regressions, and only this comparison found them. It also checks itself: a classifier that ran out of memory at 24 switches still printed "ok, equal 0/0". A gate helper caught that from the exit code and the timings.

**The independent reviewer.** One reviewer starts from the spec and the code. On the first day, a change added takes to every downloadable voice, so a voice already on the phone looked incomplete and the app fell back to the default voice. The harness and tests passed. The reviewer, running real Chromium, caught it, and the rule "check what users already have" came from that.

**The tripwire.** A Claude Sonnet subagent reads each helper's diff. It finds leads, not verdicts. In one run it found unclamped decision anchors in the route editor that would make every later save fail with a 400. In another, a cached rejected promise. Its most valuable single catch was one of reach. A text-fit helper had one caller, but through a shared class and a container rule it also reached one call type on a sideways phone. Only Tod's tripwire on the fix commit found that, because it was asked about every caller.

**The layout probe.** The reviewer measures box sizes against the base tree at several phone sizes and mount orientations. The rule came from a bug that only showed on the owner's phone: a long call pushed the call card and stats row past the screen edge on every portrait phone, while the end-to-end test switched views without measuring a layout. A later top-bar fix keyed on viewport width passed its own reviewer and 178 layout checks. A pre-ship probe then found that with the UI rotated inside a landscape viewport, the fix never applied and the stop button went off screen.

**The accessibility pass.** Contrast, text size and tap targets, judged for a glance in a moving car. One catch came from a patch that changed no colour, size or target: it newly showed a secondary word at 10 to 11.5 px in grey, about 3.9:1 contrast.

**The pre-ship review.** A large model rules on the merged change, with each finding verified before anyone acts on it. One builder's report quoted a rate of 2.9 % against the owner's 1 % bar as acceptable. Tod merged it without noticing, and the review made it a must-fix. Rigs that measure against an owner bar now print OVER and exit 1. In one day, 8 releases took 11 gates and 11 pre-ship reviews; 6 of the 11 reviews changed or held a release. The reviews found 7 serious defects in code that would ship switched on, none flagged first by a builder's reviewer or the tripwire.

**The handoff's commit-time check.** A pre-commit hook compares the handoff's claims with git: the version and commit on the ship branch, which branches are merged, and the timestamp. Twice its refusal was what made Tod look. A restamp regex stopped at the first comma and silently left the header three heartbeats stale. A merge of the ship branch back into the working branch would have rolled back the project instructions and deleted ten current briefs with no merge conflict, and the hook refused it because the instructions file had no change-log entry.

**Heal.** Every heartbeat runs the harness self-test first. Its one real undo, on 11-07, followed an edit to the lane check that left an unclosed bracket. The commit line joined its steps with `;` rather than `&&`, so the broken file was pushed. Heal found the syntax failure, reverted only that change and pushed the revert. Scripted state edits now chain their commit with `&&`.

## 5. What was dropped, and why

- **The cheap third-model tripwire and its calls page.** Early tripwires ran on the second vendor's small model. Runs took 9 to 30 minutes and used millions of cached tokens, and on one risky step it returned NONE while missing two latent defects that both Claude reviewers caught. On 11-08 the owner dropped it and moved the tripwire to Claude Sonnet. The page tracking those CLI calls went with it.
- **Unattended use of the second vendor's CLI.** After its consumer terms and forum reports of suspended accounts were read, the owner made every call attended-only from 11-07: started by hand, one at a time, with the owner present. The CLI was then signed out. The pre-ship review fell back to Claude Fable, and prompts for the second-vendor model went onto a page for the owner to paste by hand. Those reviews are early reviews, never a gate.
- **Duplicate ship-diff tripwires.** A Sonnet run on each whole ship diff and on each release commit found 0 real defects in 7 ship diffs and 0 leads in 9 release commits. One of those runs missed a 320 px form-title problem that a Fable lens found. Since 11-19, Tod's ship-level tripwire runs only at a seam, where two builder branches meet in one module.
- **ETAs on the live page.** Removed on 11-13, because a timeline biases the coordinator to rush or to drag. Progress is roadmap steps done. Agent time boxes stayed, as stop rules against stalls and cost.
- **Early Fable branch reviews (weighed and not adopted).** On 11-14's numbers, a held release cost about one fix helper ($8 to $18), a re-gate ($1 to $2) and a second review, which was less than a Fable review of every branch would cost. Fable stayed at the pre-ship review.

## 6. What a new adopter should expect to tune

- **Tier triggers.** The reach, layout, what's-drawn, tests and switch triggers fit a phone UI and a voice path. Recount reviewer and probe catch rates on your own first few dozen patches, and move a shape to the fast path only on a record of zero catches.
- **Model split.** Which model reviews, which runs the tripwire, and which builds depend on your plan's limits and current prices. Keep the tripwire cheap and in the background, and never make it a gate.
- **Second-vendor use.** Read that vendor's terms before automating anything. A by-hand prompt page costs nothing to keep and loses little.
- **Heartbeat cadence and quiet pause.** Hourly suited a single owner who was often away. A team with more wake-ups can run it less often.
- **Time boxes.** Set them from your own rig times. The ones here assumed 4-core cloud machines and never two heavy rigs at once.
- **The comparison harness.** It is the most project-specific part. Its value comes from the exact gate (every new switch off equals the old tree) and from rigs that drive inputs the way real hardware can. Budget real time for building it.
- **Deploy policy.** The ship-branch-only deploys, batched ships and release script answer one host's daily cap. Adapt them to yours.
- **Retro-log volume.** About 75 lessons on the busiest day, falling to a handful a day. Expect the same curve, and keep generic rules apart from project specifics.

## How these were counted

Each count stops at 2026-11-27.

| Number | How it was counted |
|---|---|
| Releases, versions, dates | Commits on the ship branch's first-parent line dated from 2026-11-06, whose subject starts `vX.Y.Z:` or `Release vX.Y.Z:`; versions are the distinct `X.Y.Z` in those subjects. |
| Briefs, reports, helper names | Helper brief files and helper report files in the scratch folder, each added by 2026-11-27; names are the union of the two sets of file stems, lower-cased. |
| Helper cost | Every dollar figure recorded for a named helper: its done line in the scratch folder's notes, the handoff or a commit message; the handoff archive's `<Name>Tod ($x.xx` entries, and the largest figure in its report's cost section. One value per helper (its largest); values under $0.50 or over $150 excluded. |
| Tripwire runs, leads, fixes | Rows of the tripwire log (`templates/tripwire-log.md` is its shape); the result is the text after the third ` · `. Leads: the result doesn't start `NONE`. Fixes: the result matches `\bfixed\b`. |
| Majors and blockers | Results matching `\b(majors?\|blockers?)\b`, case-insensitive (50), then dropping each mention preceded in its clause by "no", "none" or "0" (26). |
| Ledger rows by model | Rows of the red-team ledger (`templates/ledger.md`), grouped by the model column. |
| Change-log entries | The harness change log (`tools/harness/hlog.py` writes it), counted by kind; owner approvals are `begin` entries that carry the owner's words. |
| Retro-log lines | Dated entries in the playbook's retro log. |
| Audit figures | The audit's figures as the project instructions recorded them on 2026-11-19. |
| Retrospective figures (8 releases, 11 reviews, 6 changed or held, 7 serious defects; held-release cost) | The day's retrospective and the retro-log lines dated 2026-11-14 and 2026-11-15. |
