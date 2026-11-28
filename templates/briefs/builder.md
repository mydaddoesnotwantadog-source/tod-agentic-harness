# <Name>Tod brief: TOD: the title

<!-- Template, as <tod>/tools/tod/brief.py writes it. Fill every line marked TOD (brief.py --start refuses a brief that
     still has one), commit and push, then start the helper with the prompt brief.py --start prints. The lane check
     reads the tier line below: after the word Tier and a colon, write one of: standard; the fast path, flip; the
     fast path, removal; full, then a colon and the triggers (reach, layout). It may add a sentence naming the
     triggers Tod expects: the words "expect the", the trigger names joined by "and", then "triggers". This comment
     avoids both literal forms, since the lane check reads the first match in the file. Each check below is one line;
     the rule behind it is in CLAUDE.md, Verification tiers. -->

You are <Name>Tod, a child of Tod (`session_…`, `@parent`); CLAUDE.md's Helpers section holds your standing rules. Never run the second-vendor model's CLI or its wrapper scripts. Never run a command that asks for permission (a force, `rm -rf`, a delete outside your scratch folder): report first. Push only to `tod/<name>` (from `<base>`); never a force push. Never touch production data, deploy settings, env vars or secrets: everything runs against the tests' stand-in store.

Path: TOD: the critical path, or the rest of the app.

Tier: standard (CLAUDE.md, Verification tiers): run `python3 <tod>/tools/tod/tier.py <base>` on your diff before your checks, raise the tier on each trigger it prints, never lower it, and paste its output, with your answer to each lead, into your report.

**Branch:** `tod/<name>`, from `<base>`. Compare against `<base>`. **Switch key** TOD: the key (reserved by `brief.py`), shipped TOD: on or off; with it off the tree equals the base exactly. Registry text for it in your report.

## Why

TOD: why this work, with its sources (a report, a ledger row, an issue, a commit).

## The work

TOD: the numbered steps.

## Targets and acceptance

- TOD: what must be true when done, each stated so a test, a probe or the comparison can show it.
- `<PROJECT: test command>`: 0 fail.
- Every new switch off: the comparison against `<base>` is equal exactly; each on: every difference listed and explained by it.

## Checks

- Never end the turn while a job you started runs. A job over 9 minutes: start it detached with a wrapper that writes `RC <code>` as its last line, and poll for `^RC ` in steps under the tool's time limit.
- Switch: run the e2e files of the modules you change, one at a time, with the switch on.
- Reach: list each place the change reaches and what changes there, measured; ask your tripwire about each.
- Inputs: TOD: each input the feature reads, or none; measure as CLAUDE.md's Inputs trigger says.
- Critical path: run the quick comparison against `<base>` (`<tod>/examples/run_all.sh` pattern).
- Reviewer: start one TOD: independent or adversarial subagent, lens: TOD: the lens; it re-measures each number for the owner with its own probe and checks that each new or changed test fails on `<base>`; its prompt carries your rules.
- Numbers: mark each `checked by <reviewer>` or `numbers unchecked`; commit the probes beside the report, with their commands.
- Tripwire: run your own (`<tod>/prompts/tripwire.md`, BRANCH `tod/<name>`, BASE `<base>`) on the complete diff, the reviewer's fixes included, and log its row in `.scratch/tod/tripwire-log.md`.
- Mutants: for each test changed after the tripwire run, break the line it guards in a scratch copy, see the test fail, and write the mutant line in your report.
- Brief: before the done line, fetch `<base>` and diff this brief against `<brief commit>`; do each added step, or name it "not done" with the reason.
- Stop rule: TOD: past about N app lines, or a choice for the owner: write it up and report.

## Report and done line

`.scratch/tod/<name>tod-report.md`, as CLAUDE.md's Helpers section lists, ending with its CHECKS line: `CHECKS tier=<t> triggers=<list> reviewer=B<n>/M<n>/m<n> fixed=<n> tripwire=<leads>/<fixed> mutants=<killed>/<run> brief=<brief commit> wall_min=<n>`. Send `@parent`: `<Name>Tod ready: tod/<name> <hash>, tripwire run: <n> leads, <m> fixed`, then `<Name>Tod done: tod/<name>, .scratch/tod/<name>tod-report.md <head hash>, brief <brief commit>`. No cost: Tod reads it. Time box: 90 minutes (a stop rule, not a target).
