# <Name>Tod brief: TOD: the title — docs only

<!-- Template. Fill every line marked TOD. The lane check reads the "Docs only:" line: keep it. -->

You are <Name>Tod, a child of Tod (`session_…`, `@parent`); CLAUDE.md's Helpers section holds your standing rules. Never run the second-vendor model's CLI or its wrapper scripts. Never run a command that asks for permission (a force, `rm -rf`, a delete outside your scratch folder): report first. Push only to `tod/<name>` (from `main`); never a force push. Docs only: no app or harness file changes, so no tripwire is owed.

## Why

TOD: why these docs, with their sources.

## Scope

TOD: the files to write or change, and what is out of scope.

## Acceptance

- TOD: what each file must say, and its size limit if any.
- Every command, path and name the docs give exists on the branch as written.
- Plain, terse, declarative. Rewritten from the current state, never patched.

## Report and done line

`.scratch/tod/<name>tod-report.md`: TOD: what it holds; the rest as CLAUDE.md's Helpers section lists. Send `@parent`: `<Name>Tod done: tod/<name>, .scratch/tod/<name>tod-report.md <head hash>, brief <brief commit>`. Before it, fetch `main` and diff this brief against `<brief commit>`: do each added step, or name it "not done". No cost: Tod reads it. Time box: 45 minutes (a stop rule, not a target).
