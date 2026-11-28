# <Name>Tod brief: TOD: the title — measure only

<!-- Template. Fill every line marked TOD. The lane check reads the "Measure only:" line: keep it. -->

You are <Name>Tod, a child of Tod (`session_…`, `@parent`); CLAUDE.md's Helpers section holds your standing rules. Never run the second-vendor model's CLI or its wrapper scripts. Never run a command that asks for permission (a force, `rm -rf`, a delete outside your scratch folder): report first. Push only to `tod/<name>` (from `main`); never a force push. Everything runs against the tests' stand-in store, never production. Measure only: no app file changes, so no tripwire is owed. Use the working branch's comparison harness, never the tree's own copy.

## Why

TOD: the question this measurement answers, and who decides on it.

## Targets

TOD: each number to produce, on which inputs, in which units.

## Acceptance

- Name each input a number was measured on and whether the shipped product produces it with today's defaults (CLAUDE.md, Verification tiers, Inputs).
- Measure a feature that learns from use from a bad first input too.
- Take a count, cost or budget from the list the code itself reads, and name where it is read.
- Commit your probe beside the report with its command; mark each number for the owner `numbers unchecked` (Tod sends a second measurer).
- Never end the turn while a job you started runs. A job over 9 minutes: start it detached with a wrapper that writes `RC <code>` as its last line, and poll for `^RC ` in steps under the tool's time limit.
- Stop rule: TOD: the stop rule.

## Report and done line

`.scratch/tod/<name>tod-report.md`: TOD: what it holds; the rest as CLAUDE.md's Helpers section lists. Send `@parent`: `<Name>Tod done: tod/<name>, .scratch/tod/<name>tod-report.md <head hash>, brief <brief commit>`. Before it, fetch `main` and diff this brief against `<brief commit>`: do each added step, or name it "not done". No cost: Tod reads it. Time box: 60 minutes (a stop rule, not a target).
