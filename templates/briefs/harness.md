# <Name>Tod brief: TOD: the title — harness only

<!-- Template. Fill every line marked TOD. The lane check reads the "This is harness only:" line: keep it. -->

You are <Name>Tod, a child of Tod (`session_…`, `@parent`); CLAUDE.md's Helpers section holds your standing rules. Never run the second-vendor model's CLI or its wrapper scripts. Never run a command that asks for permission (a force, `rm -rf`, a delete outside your scratch folder): report first. Push only to `tod/<name>` (from `main`); never a force push. Everything runs against the tests' stand-in store, never production. This is harness only: no app file changes; your own tripwire is still owed (Checks). The harness change log applies: before changing a harness path, `python3 <tod>/tools/harness/hlog.py begin "why" <paths>`, and commit the log entry with the change. `<tod>/tools/harness/` and `<tod>/tools/hooks/` are the core and are not yours to change.

## Why

TOD: why this tool change, with its sources (a retro line, a missed catch, a report).

## The work

TOD: the numbered steps.

## Acceptance

- The tool's tests pass (`<tod>/tests/`), with a test for each new behaviour that fails without the change.
- `python3 <tod>/tools/harness/selftest.py` passes.
- Add one line to the doc the change belongs to (`<tod>/docs/playbook.md` or `<tod>/docs/config.md`).

## Checks

- Tripwire: run your own (`<tod>/prompts/tripwire.md`, BRANCH `tod/<name>`, BASE `main`), asked above all for silence where the tool should speak, and log its row in `.scratch/tod/tripwire-log.md`.
- Mutants: for each test changed after the tripwire run, break the line it guards in a scratch copy, see the test fail, and write the mutant line in your report.
- Brief: before the done line, fetch `main` and diff this brief against `<brief commit>`; do each added step, or name it "not done" with the reason.
- Stop rule: TOD: the stop rule.

## Report and done line

`.scratch/tod/<name>tod-report.md`: TOD: what it holds; the rest as CLAUDE.md's Helpers section lists, ending with its CHECKS line: `CHECKS tier=<t> triggers=<list> reviewer=B<n>/M<n>/m<n> fixed=<n> tripwire=<leads>/<fixed> mutants=<killed>/<run> brief=<brief commit> wall_min=<n>` (`-` where a check wasn't owed). Send `@parent`: `<Name>Tod ready: tod/<name> <hash>, tripwire run: <n> leads, <m> fixed`, then `<Name>Tod done: tod/<name>, .scratch/tod/<name>tod-report.md <head hash>, brief <brief commit>`. No cost: Tod reads it. Time box: 60 minutes (a stop rule, not a target).
