# Tod: the playbook

How a coordinating Claude Code session builds risky changes with helper sessions, a comparison harness against the shipped version, verification tiers and a red team.

**Names.** **Tod** is the coordinating session: it writes briefs, merges, ships, writes the red-team prompts and decides. **Helpers** are child sessions or subagents named `<Job>Tod` (FixTod, GateTod, WatchTod). **The owner** is the human, who talks to Tod only.

**Where the rules live.** This file is the reasoning and the full rule set; sessions load shorter files cut from it, by reader:
- `templates/CLAUDE.md` binds every session: the project's slots, the process list, Helpers and Verification tiers. Every session loads it and re-reads it after a compaction.
- `templates/TOD.md` holds the coordinator-only rules: owner questions, approvals, the handoff and compaction, the lane loop, the heartbeat and quiet pause, the change log, the red team, deploys and budget. Tod reads it at start and after each compaction.
- A project's own values (paths, commands, branch names, the critical path, the owner's bars) live in `tod.config.json` ([config.md](config.md)) or a `<PROJECT: ...>` slot. Facts go there once found, so no session guesses them.

**Kept sharp.** After every step and every mistake, Tod fixes the rule, template or tool that let it happen, without waiting for the owner to point the lesson out; a note alone is not a fix. The project's dated retro notes go in `<scratch>/retro.md`, never in a file every session reads. Lessons that became mechanisms are in [lessons.md](lessons.md).

## 1. Process by risk

| Change | Process |
|---|---|
| The critical path: code where a defect hurts a user in real time (listed in `tod.config.json`) | The step loop in full (§2) |
| Server, admin, UI | Build, one adversarial reviewer, the helper's own tripwire, the tests; checks added by what the diff touches |
| Tooling and docs | Just do them. A change to the system's own tools also gets its own tripwire (§6) |

Ship critical-path work in steps of about 300–500 switched-on lines. Lines a switch keeps off don't count against the size, and still take every check (owner).

### Checks follow the diff

An isolated patch isn't a safe one: on patches of 40 app lines or fewer, the reviewer found a real defect in 11 of 12 single-caller fixes and 19 of 27 shared ones. So a helper's checks are set by its diff's shape and reach, never its size or isolation. The binding text is Verification tiers in `templates/CLAUDE.md`; this section is the reasoning.

`tools/tod/tier.py <base>` reads the diff and prints each trigger that fires, with what fired it, and leads to check by hand. Tod names the tier in the brief. The helper runs the tool on its own diff before its checks, raises the tier when a trigger fires, never lowers it, and pastes the output with its answer to each lead into its report. The lane check prints TIER BELOW DIFF when a brief's tier misses one.

**Fast path** (no reviewer), only for one of two shapes, named by Tod in the brief:
- A switch's default flipped, where the switch's earlier review and its e2e or comparison ran with it on. Not a feature first exercised on at the flip: one flip needed three fixes after a review run with it off.
- Dead code or a retired switch removed: app lines only deleted, and Tod names the code as dead. Removing a live guard, early return or back path isn't this shape.

Its checks: the tests, the helper's own tripwire, the e2e files of the modules it reaches (a flip: with it on), and on the critical path the quick comparison. A later catch in a fast-path patch moves its shape to the standard path.

**Standard path:** every other change to app files, tests or a comparison rig.
- One reviewer (independent on the critical path, adversarial elsewhere) with the brief's lens, who also checks that each new or changed test fails on the base.
- The helper's own tripwire and the tests; on the critical path, the comparison and the rest of the step loop.
- Docs and measurements owe no tripwire; a harness tool does: a tier tool's first version had three silent misses.

**Full guardrail:** the standard path, plus each check whose trigger the diff hits. Five triggers are detected by `tier.py`; the sixth is named by the brief.
- **Reach:** a changed function, CSS rule, custom property, constant or table reached from more than one screen, call type or module (follow callers to their entry points). The report lists each place it reaches and what changes there, measured; the tripwire is asked about each.
- **Layout:** a change to screen code, markup or stylesheets, to size, position, fit, rotation or resize code, or to a string drawn into a fixed-size box. The reviewer measures sizes against the base with its own probe at the project's sizes and mounts; such probes found regressions in 10 of 13 layout patches.
- **What's drawn:** a colour, font size, tap target or spacing changed; a new control or screen; text on the main screen newly shown, larger or on more lines. The reviewer adds an accessibility pass (contrast, size, targets); it caught nothing in logic-only patches.
- **Tests:** any added or changed test line, or an e2e wait. The tripwire is asked whether each can still fail; the reviewer checks each fails on the base.
- **Switch:** a new switch, or a change on a switch's on or off path. The e2e files of the modules it reaches run with it on; every new switch off equals the base. A switch never lowers the tier.
- **Inputs** (named by the brief, not detected by `tier.py`): a feature that reads an input the product must produce (a learned table, a stored setting, a sensor stream). The report names each input and shows the shipped product produces it where the feature runs.

Tod's ship checks (the gate, the pre-ship review, a seam tripwire where no pre-ship review covers the release) are outside the tiers.

## 2. The step loop

1. **Groundwork.** Prototype each open design question on a copy of the real code: one time-boxed agent per question, each reporting numbers. A design that reads well can still fail when measured: one timing budget, built as written, would have rushed most of its outputs.
2. **Spec.** Owner decisions first; rules as formulas; one seam per new rule (§3); tests, replaced rather than layered; the comparison plan; a size budget; the review and ship plan.
3. **Owner questions before the build.** Describe each option by what it was measured to do, never by what a report seemed to say. No "recommended" on an option nobody has measured: ask for the goal, measure, then offer the options.
4. **Build** in a worktree, with one builder agent (`workflows/step-build.js`).
5. **Compare against the shipped version** right after the build (§3). It finds what green tests miss: every regression of the first risky step was invisible to the unit and e2e tests.
6. **Review:** one independent reviewer; a second only for a lens the first can't cover. Never more than two. Each starts from the spec and the code, reads the builder's notes last, and checks that each new or changed test fails on the base.
7. **Fix:** one fixer, each fix checked by the finding's own repro (`workflows/step-fix.js`).
   - Owner decisions never go back into the loop: they come to Tod, then the owner. A builder can't fix them.
   - Design trade-offs go to the red team with measured options.
   - No audit loops: one reviewer per lens. A night of audits that re-raised one owner question three times took about three times as long as needed.
8. **The full rigs, once.** Middle rounds run the quick rigs and the finding's own repro.
9. **The pre-ship review** (§6).
10. **Ship:**
    1. Version and stamp with the ship tool (`commands.ship`) in a ship worktree whose dependencies are installed first; `assemble_merge.py` prints NO PACKAGES without them.
    2. The known differences go into the decision record.
    3. Merge, push the ship branch on its own, check the deploy and the live version (`templates/TOD.md`, Deploys).
    4. The working branch's project instructions go to the ship branch, logged: helpers start from the ship branch. `assemble_merge.py` prints CLAUDE.md DIFFERS until done.
    5. A retro note in `<scratch>/retro.md`.

Ship order follows readiness, not the plan; version numbers follow ship order.

## 3. The comparison harness

The pattern is in `examples/run_all.sh` and `examples/switches.mjs`.

- **Two trees, same inputs.** Drive the old tree (the shipped version) and the new one with identical inputs: the same scenarios, sensor streams and seeded randomness, through the same app loop, not a re-implementation.
- **One seam per new rule.** Each new rule is one small method a switch can put back to the old rule. Every new switch enters the tree's registry in the same commit: evidence that reproduces only on the builder's machine isn't evidence for the gate.
- **The primary gate.** With every switch off, the new tree equals the old one exactly. That proves nothing else changed.
- **A change on a switch that already ships on** is a new rule too: give it its own switch, or name it in the report with its own before and after. An off-equals-base claim says which switches it covers.
- **Classification.** Each difference is explained by the smallest set of switches that removes it; one no switch explains is a bug. The set search is lazy, capped and prints progress: one that built every subset ran out of memory at 24 switches and still printed ok.
- **Never ok on zero work.** Zero runs, or a probe with no output, prints FAIL.
- **Equal is not proof.** A comparison proves equality only over the inputs it feeds. When a change can't move any of them, "equal" means "not measured": add an input that reaches the change. A switch no rig moves isn't ready to ship.
- **Count what a change takes away,** not only what it adds: diff every output against the base tree, pair each event with the same event on the other side, and count a harm only where the rule's own threshold says it is one.
- **A data change gets an old-plus-data baseline** (the old tree plus the new data files only), so data differences don't swamp the classifier.
- **Quick and full.** The quick run checks every build and fix; the full sweeps run once, before the pre-ship review. A critical-path ship waits for its gate's full rigs: the merged tree is new. Server, admin or screen changes ship on the quick gate and e2e.
- **Harness edits run the harness's own tests before their commit.**
- **Rigs live in the harness** before the track ends; a rig left in a scratchpad gets rebuilt by the next agent.
- **A rig refuses a value** the code would silently replace with its default. A rig measuring against an owner bar prints `OVER` and exits 1 for a cell over it.
- **Check what users already have.** The harness can't see state left by the shipped version (caches, downloads, stored settings). For a change to assets, schemas or stored keys, test an upgrade from a device with the old state, in a real browser. A project whose only user is the owner may waive this until launch.
- **A test changed for a switch runs that switch; the default stays strict.** The tolerance goes in a separate test that turns the switch on. A loosened shared test hides the next regression.
- **Stand-ins model timing, not only output.** List each simulated device's simplifications (when it settles, event order, how it fails) and give each a switch to the real behaviour: a stand-in that settled inside the call hid a drop across thousands of runs.
- **The simulated world must be possible.** A fix that passed on a simulated vehicle that reversed in one second never armed on a real one. The reviewer asks "could this input happen".
- **Inputs as shipped.** A rig that builds its own inputs proves the feature, not the product (the Inputs trigger, §1). Measure a learner from a bad first input. Take a count or budget from the list the code itself reads.
- **Sweep the layout, not one example.** A change that depends on where things sit is driven at several placements, named in the report: a "never" held over 600 runs at one placement and failed at others.
- **Numeric fixes get a brute-force reference** computed independently of the fix (a fine sweep, a closed form), over every fixture.
- **Seeded randomness hides re-rolls.** Where production is unseeded, a rig mode with unseeded dice asserts that what was measured is what was played.
- **Measure what users feel,** not only what unit tests assert.

## 4. Running agents

### Briefs and models

**Briefs.** The brief is the agent's only context: the goal, the files to read, the hard rules, a time box, the output schema. A time box is a stop rule, not a target: at it, report what's done. Several short agents beat one long one.

**Which model** (`models` in `tod.config.json`):
- The strongest model (Claude Fable 5.2 by default, `models.helper_large`) goes to helpers doing long-term planning or a large implementation (past about 150 lines, or a risky critical-path build); still fewer than half of the helpers (owner).
- The default model takes small fixes, measurements, gates and verifiers.
- Claude Sonnet 5.5 runs the tripwire (`models.tripwire`); the pre-ship review is `models.pre_ship_review`.

**Write briefs with `tools/tod/brief.py <Name>Tod --kind builder|gate|measure|docs|harness`** (`--tier`, `--shape`, `--switch`, `--ships on|off`). It writes the costly rules, the tier, one imperative line per owed check, the child's tripwire, a reserved switch key and the done lines; Tod fills only the `TOD:` lines. A gate takes `--regate <first gate head>` (a scoped re-gate after a fix: only the failed parts and what the fix reaches) or `--part rigs|e2e` (a gate split over two machines, with `--head`). After the push, `brief.py <Name>Tod --start` prints the start prompt with the brief's commit from git. It refuses a brief not pushed, one with an unfilled `TOD:` line, or one naming a path on Tod's machine.

**The brief and the standing rules.** Rules every helper keeps live once, in Helpers in `templates/CLAUDE.md`; a helper reads the working branch's copy. The brief holds the task (scope, targets, acceptance checks), its tier and the reviewer's lens, and repeats only the rules whose miss is costly. The start prompt repeats the waiting rule and `date -u`, since a child weighs its first message most. Briefs also carry:
- each problem as failure cases with repros, not a fix. A reviewer's suggested fix goes in as the target and its bar, the mechanism only as a lead;
- a fix for a review finding states the finding's symptom as an acceptance check, end to end;
- a new switch's key, reserved by Tod (children given "a free key" picked the same one twice), and whether it ships on or off;
- a required property ("never smaller than today") with the test that proves it against the shipped version over realistic inputs;
- a base on another unshipped branch names that branch, which the release merges at its head, and the switch settings the release ships;
- a second path to something names the paths to keep in step; a new field in a stored format lists every writer of that format, each tested;
- a rig past 3x its known time is stopped and reported; rigs and probes are committed beside the report.

**The report** follows Helpers in `templates/CLAUDE.md`: what was built, each switch, each number marked `checked by <Name>` or `numbers unchecked`, the reviewer's numbers, every tripwire lead, a mutant line for each test changed after the tripwire ran, the tier and triggers, "For the owner", "Approvals skipped", each subagent's job. No cost: Tod reads each helper's from its session, which is the true figure. A builder's or harness helper's report ends with one `CHECKS` line (Helpers gives the form); `tools/tod/tally.py` reads it to count each check's runs and catches, and the lane check prints REPORT WITHOUT CHECKS LINE for a report that lacks it. Measure a check's catches before narrowing it.

**Scope goes in a brief, never a message.** A child takes a new message only between turns, after it has planned: work added by message was missed four times. Send extra work after the done line, or brief a new helper. A changed brief is committed; the lane check prints BRIEF CHANGED SINCE START until the report confirms it. Before its done line a helper diffs its brief against the commit it started from and does each added step, or names it not done. A message to a running child carries only a correction or a stop.

### Git and safety

- Agents never touch git; Tod commits with explicit paths. Build in worktrees.
- Back up long uncommitted work: a temp-index snapshot pushed to a side branch.
- A conflict in a generated file (a build stamp, a lockfile): regenerate it with its tool (`merge_resolvers` in `tod.config.json`); never take one side. Taking a side dropped the other side's changes to the file, both ways.
- Before merging the ship branch back into the working branch, run `tools/tod/lanes.py --merge-check`. The ship branch carries the older docs its side branches were cut with, and git applies them with no conflict. Restore each listed path; keep append-only logs as the union.
- **Assemble one branch per call** with `tools/tod/assemble_merge.py <ref> -m "<message>"`. It resolves only the conflicts every assembly meets (stamp, append-only logs, switch registry), logs the harness paths the merge brings, commits, and stops on any other conflict. Never a shell loop over branches.
- `assemble_merge.py` prints PARTIAL BRANCH (an earlier commit of a branch is in, not its head) and REGISTRY MISSING. After the last merge, run the full test suite before the gate push.
- **Before the gate push,** check switch defaults against the release plan: `tools/tod/switch_defaults.py ... --plan key=true,key=false` fails unless each planned switch reads its value and every changed default is in the plan.
- A switch Tod turns on at assembly makes a tree no builder tested: run the unit and e2e files that name it with it on, and grep the tests for its off state as a default.
- **A gate runs one head.** A fix found during the gate ends that gate; the fixed head gets a re-gate (`brief.py --regate`): only the failed parts and what the fix reaches, when the delta adds no builder branch and no switch, else a full gate. Every report line names the hash it measured. A long gate can split over two machines (`--part rigs|e2e`) on one frozen head; it passes when both parts do.
- **Before a screens gate,** a layout check across every supported width, both orientations of each mount, and every way the UI is drawn rotated or scaled, each text's size compared with the shipped version. Narrow layouts key on the app container's width, not the viewport's.
- **Chained shell lines:** `set -o pipefail`; join a check and the step it guards with `&&`, never `;` or a newline (a newline after a heredoc is an invisible `;`); a check that may exit 1 goes in as `{ cmd || true; }`.
- An edit script runs all its checks before any write. Read `git status` and `git diff --stat` before committing a chained edit.
- Long-running shell scripts wrap their body in `{ ...; exit; }` so bash parses them whole.
- A state file with a tool is changed only through the tool: hand-made dumps reflowed thousands of lines, twice. The lane check prints ROADMAP REFLOWED.

### Load, waiting and watching

- Never two heavy rigs at once on one machine: on 4 cores they slow each other about threefold.
- Parallel agents run only their own test files, never the whole suite. A failure under load is re-run alone before it counts.
- A background rig reads a frozen copy of the tree. Stop only your own jobs, by PID, never `pkill -f`.
- Keep every test run's full output in a log file: a one-off failure you can't show you can't fix.
- Whatever a run extracts, something deletes; the lane check prints DISK above 80 % used.
- **Waiting on a job.** Never end the turn while a job you started runs. A job over 9 minutes: start it detached with a wrapper that writes `RC <code>` as its last line, and poll for `^RC ` in steps under the tool's time limit.
- **Watching.** Every 15–20 minutes, check each agent's transcript is still growing and what it runs. Beside every workflow, `tools/tod/watch_agents.py <transcript dir> --max-minutes <box x 1.5> --until-done` prints `STALL?` after 10 idle minutes and `OVERTIME` past the box.
- Take durations from the session's own clock, never a report: helpers over-reported by up to 6x.

### Turns and long work

- Never end a turn with work still to do. A status report is not a stopping point: report in one line and carry on.
- End a turn only to wait for something that will wake Tod (a job, monitor, agent or wake-up it started), for an owner answer it asked for, or with the heartbeat paused on a quiet hour.
- A workflow agent's final message is its result: one ending "waiting for the notification" failed its phase.
- After a restart notice, a result whose next step isn't done is work to do now.
- Machines get replaced, mostly between turns. One workflow per phase, each phase committed before the next; agents of 10–15 minutes that replay from the journal on resume. Every loop is bounded, never "until it passes".
- After a restart: `git status` in each worktree, commit, resume the workflow from its run id, re-arm the watcher. The lane check detects a new machine and prints the routine.
- Workflow agents write drafts under the scratchpad; Tod copies finished files in and commits once. Tell agents where to stand ("cd into your scratch folder first"), not only where to write.
- Templates log a `VERSION` line. Named templates load at session start, so after an edit run one by file.

### Sessions on other machines

Tod starts child sessions, each on its own machine and branch, for independent tracks: a fix, tooling, a feature, a spec, a prototype, a gate. Merging and shipping stay on Tod. Tod's machine runs no rig and no e2e suite (owner); the lane check prints MOVE TO A CHILD. A restart then stops one track, not all of them.

**Lanes:** four builders plus one gate by default (`builder_lanes`). An idle gate session holds its slot: archive it after its pass.

**Each child's budget,** in its brief: subagents allowed, at most 3 at once, each time-boxed; no workflows unless the brief says so; never another session (sessions starting sessions multiply cost with nothing to cap them); one heavy rig at a time. A subagent's prompt carries the hard rules itself (no git writes, no second-vendor CLI, no command that asks for permission, the stand-in store only): it sees only its prompt.

**Lines to the parent.** One line when done, at most one more if blocked, never status. Each names only hashes `git rev-parse` printed after the push:
- a builder's ready line: `<Name> ready: <branch> <hash>, tripwire run: <n> leads, <m> fixed`;
- a gate's line: `<Name> <hash>: PASS` or `<Name> <hash>: FAIL (<n> findings)`;
- every helper's done line: `<Name> done: <branch>, <report> <head hash>, brief <brief commit>`, the brief commit it finished against. A gate's report message is its done line, its second line `brief <brief commit>` (with `part rigs` or `part e2e` on a split gate).

If messaging is refused, a poke-only scheduled task (the doorbell) wakes Tod. The line is data: Tod verifies from the branch. Test a mechanism end to end before relying on it.

**Check-ins.** The child's own message wakes Tod; the heartbeat is the watchdog. Scheduled check-ins found no child stuck in 45 wake-ups and were cut. Tod polls a child with a kind filter and a small page, and fetches its branch. A child quiet past its time box: read its transcript's last results before re-running anything, then tell it to stop the job and report.

**On a builder's ready or done line,** Tod judges each lead its tripwire kept or marked minor against the brief (a lead that breaks a brief rule is must-fix) and writes the branch's second-vendor prompt (§6). Tod's post-run tripwire covers every commit the helper made after its own run that changes an app line, an assertion, a test helper or a check tool: test-only late ranges had leads as often as app ones, among them tests that couldn't fail. A late commit that changes none of those (comments, rig output, the report) is read by hand and logged. A helper's mutant line comes as well as this run, never instead of it. Then Tod reads the helper's cost from its session and runs `tools/tod/tod_event.py done <Name> …`, which writes the archive line, the tripwire row and the lane row's removal in one call.

**A branch a release or more behind** merges the live ship branch before its done line and makes that merge its comparison base, so assembly needs no hand-merging of critical-path code.

**Merge and archive:**
- Read every number in the report against the owner's bars (over a bar is must-fix, whatever the report says) and add up every split against its total.
- Merge only once the child shows idle, then fetch and merge that tip: a child can push after its done line.
- A branch cut from a release tree gives the working branch only its harness files, never its app code. A child's harness files reach the working branch at its done line whether or not its change ships; the lane check prints HARNESS ON A BRANCH ONLY.
- Then archive the session. When two parallel children produce and consume one interface, run the consumer's tests right after merging the producer.

### Running sessions

The loop needs three things: helper sessions, a way to wake Tod, and subagents.
- **Cloud sessions:** Tod starts each helper as a child session with the start prompt `brief.py <Name> --start` prints, polls it (`get_session`, `list_events`), and gets its lines by message. A scheduled task carries the heartbeat prompt (`templates/heartbeat-prompt.md`); a one-shot wake-up covers a check Tod owes itself.
- **Local CLI:** one git worktree per helper, with a second `claude` started in it on that start prompt. Tod reads the done line from the report on the helper's pushed branch. `/loop` or a cron entry sends the heartbeat prompt.
- **Either way,** reviews and tripwires run as subagents inside a session, never as sessions of their own.

### The coordinator's loop

The rules are in `templates/TOD.md`; the heartbeat's procedure is `docs/heartbeat.md` and its stored prompt `templates/heartbeat-prompt.md` (about 0.5 KB, no clock times, no owner presence: it is read cold and believed). The reasoning:

- **Keep the lanes full.** When a track ends or blocks, start the next independent one from the handoff's "Ready to start" list; only work on the same code waits for a ship. An empty lane with a non-empty list is a mistake (IDLE LANES). An owner request takes the first slot.
- **Except work that waits on the owner's answers** (owner): no more options built, measured or polished for an open question, and no gate for a release whose only new parts wait on an answer. Real bugs, safety fixes and requested work still go ahead.
- **Spend compute when it solves a real problem, never to look busy.** A mechanism beats a sentence when it removes a failure.
- **The lane check,** at every wake-up and every track's end: `tools/harness/hlog.py heal`, then `tools/tod/lanes.py`, which lists agents, heavy jobs, lanes, the ready list, children to poll and every flag, and ends with `== QUIET:` or `== NOT QUIET: <reasons>`. Heal's own good-state commit doesn't break QUIET: heal runs first every hour, so it would otherwise keep every hour from reading quiet.
- Each lesson since the last check becomes a rule, template or tool change now. A condition holding work back ("after X is measured") becomes a tracked item the day it's written; otherwise ROADMAP STEP STUCK.
- **A quiet hour** (nothing running, ready or new) costs heal, the lane check and a restamp: idle heartbeats once cost as much as busy ones. The optional quiet pause also turns the heartbeat off; any other wake turns it back on first.
- **Stop** when the roadmap is shipped or the owner says stop: disable the heartbeat and say so. A quiet pause isn't a stop.
- **No timelines for Tod's work** (owner): no ETAs, countdowns or deadlines; they bias toward rushing or dawdling. Progress is the roadmap's steps done (`tools/tod/roadmap_push.py`; ROADMAP GAP for a helper no step names).

**Owner questions, approvals, deploys and budget** are in `templates/TOD.md`. The reasons behind them:
- A question of about 300 characters (the situation as the owner lives it, today, each option with one gain, one cost and one number) gets answered; long ones went unanswered.
- A number for the owner says who else measured it; `tools/tod/questions_check.py` prints OWNER QUESTION WITHOUT A CHECK. A helper's mid-work number reaches the owner only marked unchecked.
- A sensory decision comes with a live comparison page that plays or shows each option, with the question's labels.
- "Not now" isn't "never": keep the option possible later unless that costs real work today.
- A session can't change its own permissions: routine calls go in the allow rules, as a file Tod writes for the owner to commit; risky ones wait on the handoff's "For the owner" list.
- On a host whose free plan caps deploys, only ship-branch pushes deploy, each on its own and batched; no deployment in 2 minutes gets one direct deploy request, never another push.

### Cost, context and compaction

- **Cost.** Tod reads its `usage.cost_usd` when it starts and ends each workflow, track and ship, and reports the difference ("fix round: $12"). Tod reads each helper's cost from its session at the done line; reports carry none. Measure a habit's catches before cutting it (`tools/tod/tally.py`).
- **The plan's limit.** Read `rate_limit_info` before starting any helper or workflow. At the warning, start nothing but the ship path of a reviewed release, and give the owner the reset time and the choice: reaching the limit stops every session, theirs included.
- **Context.** Check Tod's context at boundaries, not excessively. Agents read and measure; Tod takes back conclusions.
- **Compaction.** Claude can't run `/compact`, not even by a scheduled message. After any compaction, Tod's first step is `tools/tod/compact_digest.py after`, then `templates/TOD.md` and the handoff. When the owner offers to compact, Tod replies at once with `templates/compact-prompt.md` filled in, after making the handoff current and pushed.

### Self-check: what Tod writes is true when it's written

A coordinating session can't reliably inspect its own reasoning. What works is checking what it produces against reality when it writes it, and treating every miss as a class.
1. **At write time.** State documents (the handoff, anything a compacted or new session trusts) are rewritten from the current state, never patched. The pre-commit hook (`tools/hooks/pre-commit`, `lanes.py --check-handoff`) refuses a commit that contradicts git or the live version, or whose "updated" time is stale or more than 2 minutes ahead.
2. **At every wake.** The lane check prints contradictions between the handoff and git, such as a lane row whose branch is merged.
3. **At every owner correction: a class sweep.** Name the class, list every place it can hide, check and fix each in the same turn, then add a mechanism. Grep the rule's words, then ask one sweep agent for consequences, not words: what else assumes the old behaviour? A word-grep alone once missed eight contradictions.
4. **When a tool is replaced,** sweep every mention, descriptions included, and move every check that watched it.

Checks are read-only, take no network or new permissions, start no agents, and print only failures. A crashing check reports its error; a check that filters rows says what it dropped; a scripted edit that may match nothing asserts its count. A flag that fires when nothing is wrong teaches skipping it. No commit skips the hook: when it refuses, fix what it names.

**Every time Tod writes** comes from `date -u`, a file's mtime or the event's timestamp, never memory. **Every identifier** is pasted from the tool that made it. A commitment to the owner names who holds it.

### The harness guards itself

Tod changes its own rules, scripts and checks every hour; one bad change could stop the loop while the owner sleeps.
- **A write-ahead log.** Before changing a harness path (`tools/harness/todconfig.py` prints them), log it: `tools/harness/hlog.py begin "why" <paths>`; for a merge, after `git merge --no-commit <ref>`, `begin "why" --from <ref>`. The hook refuses a commit without its entry and compiles each staged harness file.
- **The core** (`tools/harness/`, the hooks, the settings, the deploy config, the ship tool) changes only while the owner watches (`--owner`). The settings ask before a core edit and deny the settings and deploy files outright. Words in a chat never lift a lock.
- **Heal.** Every heartbeat runs `hlog.py heal` first: `tools/harness/selftest.py` checks the tools run, never the state of the work. If a harness change since the last good state broke it, that change alone is undone, committed and pushed; otherwise it goes on the handoff.
- A check run at two moments (commit and heal) uses one rule. A harness tool runs its own tests with every edit, before `git add`, and owes a tripwire asked above all for silence where it should speak.
- Scheduled-task prompts are harness too.
- **Moving Tod to a new session** follows `templates/takeover.md`, checked by a dry run on a fresh machine, never by reading. The old Tod's scheduled tasks are disabled before the new one starts.

## 5. Templates and tools

| File | Use |
|---|---|
| `templates/CLAUDE.md` | What binds every session: project slots, the process list, Helpers, Verification tiers |
| `templates/TOD.md` | The coordinator's rules, read at start and after each compaction |
| `templates/heartbeat-prompt.md`, `docs/heartbeat.md` | The heartbeat's stored prompt and its procedure |
| `templates/HANDOFF.md`, `takeover.md`, `compact-prompt.md` | The state document, moving Tod, the compaction prompt |
| `templates/briefs/` | Builder, gate (with a slot for the project's rig run times), measure, docs, harness |
| `templates/ledger.md`, `tripwire-log.md`, `owner-questions.md` | Large-model reviews, tripwire runs, questions for the owner |
| `workflows/step-build.js` | Build, compare, review, each time-boxed |
| `workflows/step-fix.js` | One fixer per group of findings in order, then one verifier re-running each repro and the quick comparison; carries the trade-off rule (switch, measure both, choose neither) and a "partly fixed" outcome |
| `workflows/preship.js` | The pre-ship review: lenses, refuters for each finding, measuring probes on a helper machine |
| `prompts/tripwire.md` | The tripwire's prompt and its log-row form |

**Tools:** `tools/harness/` (`hlog.py`, `selftest.py`, `todconfig.py`), `tools/hooks/pre-commit`, and `tools/tod/` (`lanes.py`, `tier.py`, `brief.py`, `compact_digest.py`, `assemble_merge.py`, `watch_agents.py`, `questions_check.py`, `switch_defaults.py`, `prompts_stale.py`, `roadmap_push.py`, `tod_event.py` for a done line's bookkeeping, `tally.py` for each check's runs and catches); `examples/switches.mjs` with a uniqueness test (a JS object silently keeps only the later of two equal keys; the lane check prints SWITCH KEY REPEATED) and `examples/run_all.sh`.

- When a run shows a template is wrong, fix the template, not only the one brief that hit it.
- The workflow templates are scripts for Claude Code's Workflow tool: edit the lines marked for editing and pass the edited text as its `script`. Make each workflow template a skill so the owner can start it by name. Every agent prompt that starts a long job says how to wait for it.
- A check run at every ship is a script, not a line retyped each time. A template never types a value it can read from the source (a version, a hash).
- A generator over dated sources writes only what it is asked for: a bare run is a dry run. A tool that writes a shared list writes only from a read holding its own last write.

## 6. The red team

- **Large models** take architecture and spec decisions before a build and the pre-ship review of risky steps. Their rulings are final on architecture; their specifics are checked against the code.
- **Spend the scarce budget last.** A check a test, a script or a model on another budget can do never takes the strongest model's run. Price a review against the re-work it saves: early reviews of every branch by the strongest model would cost more than the holds they prevent.
- **The pre-ship review** is a large Claude model (Claude Fable 5.2 by default; `models.pre_ship_review`) through `workflows/preship.js`: lenses chosen for the release, refuters for each finding, probes on a helper machine. Its lenses are asked where two or more builder branches meet: the branches that share a module, and Tod's hand-resolved merges. It is the gate. It changed or held 6 of 11 releases on its busiest day, every time after assembly.
- A pre-ship fix round hands the fixer the reviewer's own probe: a fixer's own probe missed cells the reviewer's found.
- **The second-vendor model** is an optional extra opinion, never the gate. Tod writes a prompt for each finished builder branch and for any check worth a large model's view but not a strongest-model run.
- Prompts go in the `review_prompts` folder, listed in its `open.txt` (most useful first), for the owner to paste by hand. Each carries everything inline; each answer is a list of leads, checked before any is acted on.
- **Attended only:** where a vendor CLI's terms forbid unattended use, it runs only with the owner present, one call at a time, started by hand. A credential that must not be used unattended is removed from the machine, not fenced by instructions.
- **Prompts go stale.** At every heartbeat `tools/tod/prompts_stale.py` prints REVIEW PROMPT STALE for an open prompt whose code or branch moved, or open over `red_team.prompt_days`. It comes off `open.txt` that turn, then is rewritten or dropped; a prompt marked pasted is never changed. The lane check prints REVIEW PROMPT OWED for a merged branch no prompt names.
- **Write a short question** naming files and line ranges, the options and the evidence.
- **An outside reviewer's fix is a proposal.** A verifier reproduces each finding on the live code, tries the fix and a variant, and runs the tests; the brief names the verified fix. In one batch, 7 of 15 proposed fixes were worse than the variant.
- **The tripwire** is Claude Sonnet 5.5 as a subagent with `prompts/tripwire.md`: never a gate, so it costs no dev time; a lead that takes more than minutes becomes a follow-up. It runs on each helper's own diff, on the system's own tools, and on a helper's later commits (§4, On a builder's ready or done line).
- **The seam tripwire** runs only on a release that merges two or more builder branches touching the same module and has no pre-ship review, asked where they meet. With a pre-ship review, its lenses carry the seam question: seam runs on releases a pre-ship review also covered found no real defect, while before pre-ship reviews existed the seam run caught what nothing else did. The lane check prints SEAM for a release with a seam that neither a pre-ship ledger row nor a tripwire row covers; it finds releases by `ship_subject`, which also takes a `Release v` prefix.
- Drop a duplicate tripwire run once its record is empty: whole single-branch ship diffs gave 0 defects in 7.
- A tripwire lead is a question, not a change order: answer it from what the code reads before widening a guard. Each run gets a row in the tripwire log in the prompt's exact form.
- **Fence reviewers.** Reviewers get a detached copy of the tree: a prompt rule is not a guard, and a read-only reviewer once ran `git checkout`. A CLI's read-only mode can still read any file; scan anything published for secrets.
- **Record** each large-model review in `templates/ledger.md`, naming the earlier reviews it answers; a row clears only those.

## 7. Adopting this in a project

`python3 tools/adopt.py <repo>` copies Tod to `<repo>/tod/`, writes `tod.config.json`, `CLAUDE.md` and the handoff from the templates where none exist, installs the hook and logs the adoption. Then:
- Fill `tod.config.json` ([config.md](config.md)) and every `<PROJECT: ...>` slot; check with `tod/tools/harness/todconfig.py --check` and `tod/tools/harness/selftest.py`.
- With an existing `CLAUDE.md`, merge the template's sections by hand.
- Build the comparison harness for your domain from `examples/`, and the ship tool (`commands.ship`).
- The hook is per checkout: `git config core.hooksPath tod/tools/hooks` in each clone and worktree.

Keep the step loop, the tiers, the agent rules, the self-check and the change log; turn each lesson into a mechanism. To take a newer Tod into an adopted project, follow "Upgrading Tod" in [AGENTS.md](../AGENTS.md).
