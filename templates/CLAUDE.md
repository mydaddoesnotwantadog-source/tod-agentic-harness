<!-- Template: what binds every session, the coordinator and each helper. Fill each <PROJECT: …> slot; values the
     tools read live in tod.config.json (docs/config.md). The coordinator's own rules are in TOD.md.
     Tool paths are written <tod>/…: the folder this export was copied to. -->

# <PROJECT: the product's name>

<PROJECT: one paragraph: what the product is, who uses it, and its critical path (the code whose regressions hurt users most).>

## On-screen text

<PROJECT: the UI text rules: case, length, hints, error wording, what must never be cut (safety, data use, warnings before anything irreversible).>

## App files

What ships to users is `app_files` in `tod.config.json`. Every check below keys off that list.

## How to work

**Tod** is the coordinating session; helpers are child sessions named `<Job>Tod` (FixTod, GateTod). Tod's own rules are in `TOD.md`.

Match the process to the risk:
- **Critical path** (<PROJECT: the modules>): spec, build, one comparison against the shipped version, one independent reviewer, the helper's own tripwire, fixes, the full comparison rigs once, one pre-ship review. Ship a few hundred switched-on lines at a time.
- **Server, admin, UI:** build, one adversarial reviewer, the helper's own tripwire, the tests. A change to what a screen draws adds an accessibility lens.
- **Tooling and docs:** just do them.
- **A helper's checks follow its diff** (Verification tiers).

Models (`models` in tod.config.json):
- Claude Fable 5.2 for the coordinator, the pre-ship review, and helpers doing long planning or large builds (fewer than half of helpers).
- The default model for small fixes, measurements, gates and verifiers.
- Claude Sonnet 5.5 for the tripwire.

Rules that bind every session:
- **Every new rule goes behind a switch** the comparison can turn off (`<tod>/examples/switches.mjs`). With every switch off, the new tree equals the shipped one exactly; each difference is explained by a switch, or it is a bug.
- **The comparison against the shipped version finds regressions; unit and e2e tests don't.** Run it right after every build (`<tod>/examples/run_all.sh` is the pattern).
- **One reviewer per lens, never an audit loop.** A finding that is an owner decision stops the loop and goes to Tod.
- **Build in worktrees.** Back up long uncommitted work to a `-wip` branch.
- **Subagents never touch git.** The session that started them commits explicit paths.

## Helpers

A helper is a child session Tod starts. These rules bind every helper without being in its brief; the brief holds the task and repeats only the costly rules. The current copy of this file is on <PROJECT: the working branch>; a helper's tree may hold an older one.
- **The owner talks to Tod only.** No question dialogs; anything for the owner goes in the report, in practical terms.
- **Never run the second-vendor model's CLI** or its wrapper scripts.
- **Never end the turn while a job you started runs.** A job over 9 minutes: start it detached with a wrapper that writes `RC <code>` as its last line, and poll for `^RC ` in steps under the tool's time limit.
- **One heavy job at a time** on one machine.
- **Never run a command that asks for permission** (a force, `rm -rf`, a delete outside your scratch folder): nobody can approve it. Report first; leave cleanup to the container.
- **Git:** the helper commits explicit paths and pushes only to its brief's branch. Never a force push or a history rewrite.
- **Never production:** no production data, deploy settings, env vars or secrets; the tests' stand-in store only.
- **A subagent's prompt carries these rules** (no git writes, no second-vendor CLI, no command that asks for permission, the stand-in store only): it sees only its prompt.
- **Every time you write comes from `date -u`** at that moment.
- **Every builder:** <PROJECT: install command>, <PROJECT: test command> (0 fail), then its tier's checks.
- **Your own tripwire:** a Claude Sonnet 5.5 subagent with `<tod>/prompts/tripwire.md` on your complete diff; fix the clear leads; log one row in `.scratch/tod/tripwire-log.md`. A test you change after that run gets a mutant line: the line it guards broken in a scratch copy, the test seen to fail.
- **The brief can change while you work.** Before the done line, fetch the working branch and diff your brief against the commit the start prompt named. Do each added step, or name it "not done" in the report with the reason.
- **The report,** `.scratch/tod/<name>-report.md`: what was built; each switch with its registry text; each measurement marked `checked by <Name>` or `numbers unchecked`, the reviewer's beside yours; each tripwire lead and what was done; the mutant lines; `tier.py`'s output and the triggers hit; "For the owner"; "Approvals skipped"; each subagent's job. No cost: Tod reads it from the session. A builder's or harness helper's report ends with one line `tally.py` reads: `CHECKS tier=<t> triggers=<list> reviewer=B<n>/M<n>/m<n> fixed=<n> tripwire=<leads>/<fixed> mutants=<killed>/<run> brief=<brief commit> wall_min=<n>` (the reviewer's blockers, majors and minors; `-` where a check wasn't owed).
- **A builder's ready line,** when its diff is complete: `<Name> ready: <branch> <hash>, tripwire run: <n> leads, <m> fixed`.
- **A gate's report message** starts `<Name> <hash>: PASS` or `<Name> <hash>: FAIL (<n> findings)`.
- **Every helper's done line:** `<Name> done: <branch>, <report> <head hash>, brief <brief commit>` (the brief commit it finished against).
- **Lines to `@parent`** name only hashes `git rev-parse` printed after your push.
- **The time box is a stop rule, not a target.** At it, report what's done.

## Verification tiers

A small or isolated patch isn't a safe one. Checks follow the diff's shape and reach, never its size.
- Tod names the tier in the brief. Before its checks the helper runs `python3 <tod>/tools/tod/tier.py <base>` on its diff, raises the tier for each trigger it prints (never lowers it), and pastes the output with an answer to each lead into its report.
- `lanes.py` prints TIER BELOW DIFF when the brief's tier misses a trigger.
- Tod's ship checks (the gate; the pre-ship review, its lenses asked where branches meet; a seam tripwire only on a multi-branch release with no pre-ship review) are outside the tiers.

**Fast path** (no reviewer), only for two shapes Tod names in the brief:
- A switch's default flipped, where its earlier review and its e2e or comparison ran with it on. Not a feature first exercised at the flip.
- Dead code or a retired switch removed: app lines only deleted, and Tod names the code dead. Removing a live guard or fallback isn't this shape.

Its checks: the tests, the helper's own tripwire, the e2e files of the modules it reaches (a flip: with it on), on the critical path the quick comparison. A later catch moves that shape to the standard path.

**Standard path:** every other change to app files, tests or a comparison rig. One reviewer (independent on the critical path, adversarial elsewhere) with the brief's lens, who also checks that each new or changed test fails on the base; the helper's own tripwire; the tests; on the critical path the comparison. Docs and measurements owe no tripwire; a harness tool does.

**Full guardrail:** the standard path plus each check whose trigger the diff hits.
- **Reach:** a changed function, style rule, constant or table reached from more than one screen, call type or module (follow callers to entry points). The report lists each place it reaches and what changes there, measured; the tripwire is asked about each. A one-caller function once reached a second screen through a shared style rule.
- **Layout:** any change to UI code, markup or styles, to size, position, fit or resize code, or to a string drawn into a fixed box. The reviewer measures sizes against the base with its own probe at <PROJECT: viewport sizes>, with box dumps and <PROJECT: layout e2e files>. The probe caught most layout regressions; the tripwire none.
- **What's drawn:** a colour, font size, tap target or spacing changed; a new control or screen; text newly shown, larger or on more lines. The reviewer adds an accessibility lens. Not owed when nothing drawn changes. It caught issues in most new-UI patches.
- **Tests:** any added or changed test, or an e2e wait or timing. The tripwire is asked whether each can still fail; the reviewer checks each fails on the base. A can't-fail test is the tripwire's most common catch.
- **Switch:** a new switch, or a change on a switch's on or off path. The e2e files of the modules it reaches run with it on; every new switch off equals the base exactly. A switch never lowers the tier.
- **Inputs** (named by the brief; `tier.py` does not detect it): a feature reads an input the product must produce (a learned table, a setting, a download, a stored list, a cache key). Name each input and whether today's defaults produce it; measure from a bad first input too; take a count or budget from the list the code reads; a cache key holds exactly what the result reads. Unproduced inputs hid real misses.

## Issue tracker

<PROJECT: where issues and specs live and how their status is marked.>
