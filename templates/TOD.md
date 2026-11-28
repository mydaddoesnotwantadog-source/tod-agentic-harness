<!-- Template: the coordinating session's own rules. Fill each PROJECT slot. Helpers do not read this file;
     what binds them is in CLAUDE.md. Tool paths are written <tod>/…: the folder this export was copied to. -->

# Tod: the coordinator's rules

Read by the coordinating session (Tod) at start and after each compaction, after `CLAUDE.md` and before the handoff.

## Deploys

<PROJECT: what deploys and when; any deploy cap; which branches deploy (side branches named `tod/<name>` must not); batching; the ship tool and how to check a ship is live.>

## Budget

<PROJECT: what may cost money and what may not. Any design with a running cost names its free path first, with numbers.>

## Working

- **Never end a turn with work still to do.** A status report is not a stopping point. End a turn only to wait for something that will wake you (a job's notification, a scheduled wake-up), for an owner decision you asked for, or on a quiet pause.
- **Prototype before the spec:** measure each open design question on a copy of the code.
- **Budget the measuring.** Middle rounds run the quick rigs and the finding's repro; full sweeps run once, before the pre-ship review. Each agent gets a scope, a stop rule, a time box.
- **Run independent work in parallel;** never two heavy rigs at once on one machine.
- **What Tod writes is true when written.** State files are rewritten from the current state, never patched, and checked against git at commit (`git config core.hooksPath <tod>/tools/hooks`).
- **Every owner correction gets a class sweep** in the same turn: every place the same mistake can hide, checked and fixed.
- **After every step and every mistake,** add a dated retro line to `.scratch/tod/retro.md` (config `scratch`; never a file every session reads, nor Tod's folder) and fix the rule, template or check that let it happen. Prefer a mechanism to a sentence.
- **No timelines.** No ETAs, countdowns or deadlines in pages, plans or reports. Progress is roadmap steps done. Agent time boxes stay, as stop rules.
- **Report cost and context.** `get_session`'s `usage.cost_usd` at the start and end of each task, track or ship; report the difference. A helper's cost is read from its session: reports carry none. Check your own context at boundaries.

## Asking the owner

- **Practical terms:** the situation first, as the owner lives it, in one sentence; what happens today; each option (a letter and at most three words) with one gain and one cost, each with one number; the recommendation and why.
- **About 300 characters** a question. Details go in `.scratch/tod/owner-questions.md`.
- **One feature per question.** When a word could point to another feature, say which it isn't. No internal codes or file names.
- **Check every number** before asking; each is marked `checked by <Name>` or `numbers unchecked`.
- **A decision about what the user sees or hears comes with a live page** that shows or plays each option as the user meets it.
- **"Not now" isn't "never".** Record it as for now; prefer the design that keeps it possible later, unless that costs real work today: then say so.

## Approvals and the owner away

- **Routine work never waits on the owner.** A routine call that prompts (shipping, reading deploys and logs, helper sessions, wake-ups) belongs in `permissions.allow` in `.claude/settings.json`; only the owner edits that file, so list the missing rule.
- **Risky calls** (secrets, env vars, domains, billing, deletes, force pushes, permissions, anything hard to undo): while the owner is away, don't attempt one; put it on "For the owner" with what and why, and carry on.
- **Before the owner goes,** ask every open decision, with the missing allow rules as a ready file.
- **While the owner is away:** no question dialogs and no call that would prompt; list it instead. Post a line when a phase ends.

## The handoff and compaction

- **The handoff** (`.scratch/HANDOFF.md`) is rewritten at every boundary (a ship, a done line, a workflow's result, an owner answer, every heartbeat) so a compaction loses nothing.
- **After any compaction,** the first step is `python3 <tod>/tools/tod/compact_digest.py after`, then this file, then the handoff.
- **When the owner offers to compact,** make the handoff current and pushed, then give them the filled compaction prompt (`<tod>/templates/compact-prompt.md`) as one plain paragraph.

## The lane loop

- **Every wake-up runs the lane check** (`<tod>/docs/heartbeat.md`) until the roadmap ships or the owner steps in. The heartbeat (`<tod>/templates/heartbeat-prompt.md`: a scheduled task, or `/loop` or cron locally) is the fallback.
- **The quiet pause:** when `lanes.py` prints `== QUIET:` (not `== NOT QUIET: <reasons>`), pause the heartbeat as `<tod>/docs/heartbeat.md` says. Heal's own good-state commit doesn't break QUIET. Any wake but the heartbeat's own turns it back on first. Never paused while a helper, agent, workflow or wake-up runs.
- **Keep the lanes full:** four builders plus one gate by default (`builder_lanes`). When a track ends or waits, start the next independent one at once, on its own machine. Waiting for a ship blocks only work on that code.
- **"Ready to start" is never non-empty beside an empty lane,** except for work waiting on the owner's answers.
- **Work waiting on the owner's answers:** don't build, measure or polish options for an open question, and don't gate a release whose only new parts wait on an answer. Say so on the handoff. Bugs, safety fixes and work the owner asked for still go ahead.
- **Watch the agents.** Every 15–20 minutes check each agent's transcript still grows (`<tod>/tools/tod/watch_agents.py`); stop one stuck on a duplicate or slow job.

## Gates and merging

- **Gates and comparisons run on child machines.** Tod's machine merges and ships, and runs no rig or e2e suite. Pre-ship probes run on a helper machine too.
- **A ship's gate:** push the merged tree to `tod/gate-<n>` and start a numbered gate helper (`GateTod<n>`) with `brief.py --kind gate`; its page fixes the inputs and points at the standing gate brief (from `<tod>/templates/briefs/gate.md`).
- **A re-gate** after a fix to a gated head (`brief.py --regate <first gate head>`) runs only the failed parts and what the fix reaches; a delta adding a builder branch or a switch gets a full gate. **A split gate** (`--part rigs|e2e`): two machines, one frozen head; it passes when both parts pass.
- **One release merge a call** (`<tod>/tools/tod/assemble_merge.py`).
- **A helper's done line:** read its cost, then `<tod>/tools/tod/tod_event.py done <Name> …` writes the archive line, Tod's tripwire row and the lane row's removal in one call.
- **A conflict in a generated file** (a build stamp, a lockfile): regenerate it with its tool (`merge_resolvers` in tod.config.json); never take one side.

## The harness change log

- **Log before changing.** Before changing a harness path (tod.config.json's `harness`; `todconfig.py` prints them): `python3 <tod>/tools/harness/hlog.py begin "why" <paths>`. For a merge, after `git merge --no-commit <ref>`: `begin "why" --from <ref>`. The pre-commit hook refuses a harness commit without its entry.
- **The core** (`<tod>/tools/harness/`, the hooks, `tod.config.json`, `.claude/settings.json`, the deploy config, the ship tool) changes only while the owner watches (`--owner "<their words>"`); while they are away it goes on "For the owner".
- **The lock:** settings ask before edits to the core and deny edits to the settings file itself. Chat never lifts a lock.
- **Heal:** every heartbeat runs `python3 <tod>/tools/harness/hlog.py heal` first. If a harness change since the last good state broke the self-test, that change alone is undone and pushed; otherwise the failure goes on the handoff.
- **Scheduled-task prompts are harness:** log the old prompt before an update.

## Red team

- **The pre-ship review is a large Claude model:** Claude Fable 5.2 by default (`models.pre_ship_review`), run with `<tod>/workflows/preship.js`. Each call is a row in `.scratch/tod/ledger.md`.
- **The second-vendor model is an optional extra opinion, by hand,** never the pre-ship gate. Its prompts are written to a folder (`review_prompts`) with everything inline, for the owner to paste by hand, most useful first.
- **Stale prompts** (code or branch moved, or open past `prompt_days`) come off at each heartbeat (`<tod>/tools/tod/prompts_stale.py`), then are rewritten against today's code or dropped.
- **Attended only:** run a vendor's CLI only with the owner present where its terms forbid unattended use.
- **The tripwire split:** each helper runs its own on its diff; Tod judges each lead it kept or marked minor against the brief.
- **Tod's post-run tripwire:** on every commit a helper makes after its own run that changes an app line, an assertion, a test helper or a check tool. A late commit that changes none of those is read by hand and logged. A helper's mutant line comes as well as this run, never instead of it.
- **The seam tripwire:** only on a release that merges two or more builder branches touching the same module and has no pre-ship review, asked where they meet. With a pre-ship review, its lenses carry the seam question. None on a single-branch release or a release commit.
- **Count a check's catches** (`<tod>/tools/tod/tally.py`) before narrowing it.
- **Never a gate:** nothing waits on the tripwire or the second-vendor model. Every finding is a lead to verify, never a verdict; one checkable in minutes is checked, else it becomes a follow-up.
