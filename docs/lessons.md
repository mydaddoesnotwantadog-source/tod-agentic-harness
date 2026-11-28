# Lessons that became mechanisms

Tod was built in about three weeks of continuous work on one product. Every mistake got a dated retro note, and the rule was to fix the thing that let it happen, preferring a mechanism over a sentence. This file keeps 36 of those lessons: the ones a newcomer learns most from, each ending in a mechanism this repository ships. Each entry: the date, the lesson, and what now enforces it. Tool names are this repository's ([playbook](playbook.md), §5).

## Handoff truth

- **2026-11-07 · A handoff patched, never rewritten.** Within hours of appending and patching rows, its header was 90 minutes stale and finished helpers still had live rows. **Mechanism:** live sections are rewritten from the current state; the pre-commit hook (`lanes.py --check-handoff`) refuses a stale "updated" time, and the lane check prints HANDOFF STALE.
- **2026-11-07 · Times typed from a sense of elapsed time.** The coordinator wrote a stamp nine minutes in the future and owner answers dated before they came. **Mechanism:** the hook refuses a stamp more than 2 minutes ahead of the clock; every written time comes from `date -u`, a file's mtime or the event's timestamp.
- **2026-11-07 · A stored prompt kept a stale fact.** The heartbeat's prompt said when the owner would be back, hours after it stopped being true; a scheduled prompt is read cold and believed. **Mechanism:** stored prompts carry no clock time or presence (`templates/heartbeat-prompt.md`), and their edits are logged as harness changes (`hlog.py begin`).
- **2026-11-16 · Helpers missing from the record.** 34 finished helpers of one night were in neither the handoff nor the archive. **Mechanism:** `lanes.py` prints HELPER NOT IN THE HANDOFF OR ARCHIVE for every recently briefed helper that neither names.
- **2026-11-16 · A number reached a decision from its builder alone.** Six times in one night a second measurer changed a number an owner question gave. **Mechanism:** `questions_check.py`, run by the lane check, prints OWNER QUESTION WITHOUT A CHECK for an entry with a number and no `checked by <Name>` or `numbers unchecked`.

## Lanes and helpers

- **2026-11-07 · A child finished unseen.** A helper finished in 7 minutes; its lane sat idle 23 minutes because nothing woke Tod. **Mechanism:** fixed one-line ready, gate and done lines to the parent session, a poke-only scheduled task as the doorbell, and the heartbeat as watchdog.
- **2026-11-07 · A gate on the coordinator's machine.** Tod ran a ship's gate where it also merged and launched helpers. **Mechanism:** a reusable gate brief run by a child (`templates/briefs/gate.md`); `lanes.py` prints MOVE TO A CHILD for a rig or e2e process on Tod's machine.
- **2026-11-13 · Lanes open with the roadmap full.** Tod started no builder for 45 minutes with 56 buildable steps waiting, because the ready list held only owner-blocked items. **Mechanism:** `lanes.py` prints IDLE LANES whenever builders are under `builder_lanes`, naming what to start.
- **2026-11-14 · Children idle on a promised wake-up.** Helpers ended a turn with a rig in the background and sat idle 7 to 40 minutes; it recurred despite the brief. **Mechanism:** the start prompt from `brief.py --start` carries the waiting rule: long jobs run detached with an `RC <code>` last line, polled under the tool's limit.
- **2026-11-16 · Two helpers took the same switch key.** Each brief said "a free key". **Mechanism:** `brief.py --switch` reserves a key in a committed file; the registry test refuses a key written twice; `lanes.py` prints SWITCH KEY REPEATED.
- **2026-11-16 · A gate stuck on a prompt after passing.** It ran a forced cleanup that asks for permission, which nobody could approve, and never reported. **Mechanism:** every brief from `brief.py` says report first and never run a command that asks for permission.
- **2026-11-23 · A brief pointed at files on Tod's machine.** A child on its own machine can't read Tod's scratchpad. **Mechanism:** `lanes.py` prints BRIEF NAMES TOD'S MACHINE; `brief.py --start` refuses such a brief, an unpushed one, and one with an unfilled `TOD:` line.
- **2026-11-24 · Scope sent by message wasn't done, four times.** A child takes a new message only between turns, after it has planned. **Mechanism:** scope goes into the committed brief; `lanes.py` prints BRIEF CHANGED SINCE START until the report confirms the change.
- **2026-11-24 · A held condition never became work.** Four built features waited a week behind a note that never became a question, a check or a helper. **Mechanism:** `lanes.py` prints ROADMAP STEP STUCK for a step no helper or pending release holds.
- **2026-11-24 · A lesson in one brief, not the template.** Three gates in a row lost a rig run to the tool's foreground limit, because the shared template still said "foreground". **Mechanism:** the gate template runs long jobs detached; lessons go into templates, not the one brief that hit them.

## Verification tiers

- **2026-11-19 · An isolated patch isn't a safe one.** An audit of 247 tripwire rows and 81 reports found the reviewer caught real defects in 11 of 12 small single-caller fixes. **Mechanism:** `tier.py`: checks follow a diff's shape and reach, a fast path only for a reviewed switch flip or dead code, and TIER BELOW DIFF in the lane check.
- **2026-11-18 · A shared helper reached further than its report said.** A text-fit change for one screen also governed another screen's text; only a tripwire asked about every caller found it. **Mechanism:** `tier.py`'s reach trigger: the report measures every place a shared change reaches, and the tripwire is asked about each.
- **2026-11-19 · A harness tool without a tripwire had three silent misses.** `tier.py` printed nothing for three trigger cases. **Mechanism:** `brief.py`'s harness kind writes a tripwire line, asked above all for silence where the tool should speak.
- **2026-11-23 · Four helpers measured on inputs no device had.** Each built a learned table inside its rig; the shipped app had learning off, so the counts were zero for users. **Mechanism:** the Inputs trigger, named by the brief: the report shows the shipped product produces each input the feature reads.
- **2026-11-14 · "Never smaller" was a claim, not a test.** The builder checked three strings; the pre-ship reviewer found the commonest phone widths 3 px smaller. **Mechanism:** a brief's required property comes with a named test against the shipped version over realistic inputs.

## Comparison harness and switches

- **2026-11-06 · Green tests, three regressions.** Unit and e2e tests stayed green through three regressions on the real-time path; only the old-versus-new comparison found them. **Mechanism:** `workflows/step-build.js` runs the comparison right after every build.
- **2026-11-07 · A harness grew past itself and said ok.** The classifier built every subset of 24 switches, ran out of memory, and printed "ok, equal 0/0". **Mechanism:** a lazy, capped set search; zero runs or an empty probe prints FAIL (`examples/run_all.sh`).
- **2026-11-07 · The gate's inputs couldn't reach the change.** Two new rules compared equal on every run because no scenario contained their features. **Mechanism:** the quick comparison runs the feature rigs; a switch no rig moves is held until one does.
- **2026-11-14 · A fix passed on an impossible vehicle.** It passed on a simulated input that changed in one second, and never fired on a real one. **Mechanism:** "the simulated world must be possible" in the `step-build.js` comparison and review prompts.

## Tripwire and reviews

- **2026-11-07 · A read-only reviewer ran `git checkout`.** Its prompt forbade it; only the permission check stopped it. **Mechanism:** reviewers read from a detached worktree of their own. A prompt rule is not a guard.
- **2026-11-08 · A loosened test with a missing value.** `first(on) <= first(off)` passed when the output never happened (`null <= n` is true); a reviewer, a pre-ship review and a gate missed it. **Mechanism:** `prompts/tripwire.md` names comparisons against a value that can be missing, and the reviewer runs each new test against the base to see it fail.
- **2026-11-13 · Merge seams only a seam check could see.** Two branches, each right alone, lost each other's behaviour when merged. **Mechanism:** `lanes.py` prints SEAM for a release whose branches meet in one app file with no tripwire run covering it.
- **2026-11-24 · Review prompts went stale.** Ten hand-pasted prompts sat up to five days while their questions were settled elsewhere. **Mechanism:** `prompts_stale.py`, run at every heartbeat, prints REVIEW PROMPT STALE; `lanes.py` prints REVIEW PROMPT OWED for a merged branch no prompt names.

## Merges and ships

- **2026-11-07 · A generated file resolved by taking a side.** `--theirs` lost new assets; later `--ours` dropped a branch's other changes to the same file. **Mechanism:** `merge_resolvers` regenerates the file with its tool at assembly (`assemble_merge.py`), and any other conflict stops the run.
- **2026-11-14 · A ship-branch merge rolled back docs with no conflict.** The ship branch held the older copies side branches were cut with. **Mechanism:** `lanes.py --merge-check` lists every doc a merge rolls back, narrowed to lines our side added after it cried wolf.
- **2026-11-14 · A merge brought a switch in on.** A branch had a switch on for its own runs; the plan said off. **Mechanism:** `switch_defaults.py --plan` fails unless the merged tree matches the release plan.
- **2026-11-23 · A release carried a helper branch only partly.** A branch built on another was merged alone, missing that helper's reviewed fix. **Mechanism:** `assemble_merge.py` prints PARTIAL BRANCH, REGISTRY MISSING, and a reminder to run the full suite before the gate push.

## Cost and the harness guarding itself

- **2026-11-08 · The idle heartbeat cost as much as a busy one.** 245 wake-ups at about $1 each, many with nothing to do. **Mechanism:** the quiet hour and the optional quiet pause; `lanes.py` ends with `== QUIET:` or `== NOT QUIET: <reasons>`.
- **2026-11-07 · A self-modifying system with no way back.** One bad change to its own checks could stop the loop overnight. **Mechanism:** `hlog.py` (a write-ahead log of harness changes), `selftest.py`, and `hlog.py heal` at every heartbeat, undoing only the change that broke the self-test.
- **2026-11-14 · Harness files stranded on held branches.** A branch whose change never shipped carried rigs the gate needed. **Mechanism:** `lanes.py` prints HARNESS ON A BRANCH ONLY, comparing content, not file names.
- **2026-11-20 · A class sweep by words missed eight contradictions.** A grep of a new rule's words missed places that said the opposite in other words. **Mechanism:** the class sweep is a grep plus one sweep agent asked what else assumes the old behaviour, fixed in the same turn.
