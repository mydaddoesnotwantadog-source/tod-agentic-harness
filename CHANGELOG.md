# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-11-28

First public extraction, made generic from the harness that grew inside one app's repository.

### Added

- The playbook (`docs/playbook.md`): process by risk, the step loop, the comparison harness, running agents, the red
  team.
- Rule templates: `templates/CLAUDE.md` for every session and `templates/TOD.md` for the coordinating session, with
  `<PROJECT: ...>` slots.
- State and brief templates: the handoff, five helper briefs (builder, gate, measure, docs, harness), takeover, the
  compaction prompt, the heartbeat prompt, the ledger, the tripwire log, owner questions.
- `tools/adopt.py`: adopt Tod in a repository without overwriting anything.
- `tools/tod/`: `lanes.py` (the lane check), `tier.py` (the verification a diff owes), `brief.py` (helper briefs and
  start prompts), `assemble_merge.py`, `compact_digest.py`, `questions_check.py`, `switch_defaults.py`,
  `prompts_stale.py`, `roadmap_push.py`, `watch_agents.py`, `tally.py` (each check's runs and catches),
  `tod_event.py` (a helper's done-line bookkeeping in one call).
- `tools/harness/`: `hlog.py` (the harness change log, the protected core, heal), `selftest.py`, `todconfig.py` (one
  config file, `tod.config.json`, checked for unknown keys and wrong types).
- The pre-commit hook: refuses an unlogged harness change and a handoff that contradicts git or the clock.
- Workflow templates: one risky step, its fix round, the pre-ship review.
- The tripwire prompt (`prompts/tripwire.md`).
- A runnable example of the switch registry and the comparison against the shipped version (`examples/`).
- Docs: config reference, heartbeat, lessons, case study; `AGENTS.md` for coding agents; `llms.txt`.
- Tests for every tool, a smoke test that adopts Tod into an empty repository, and CI on Linux and macOS.

[Unreleased]: https://github.com/mydaddoesnotwantadog-source/tod-agentic-harness/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/mydaddoesnotwantadog-source/tod-agentic-harness/releases/tag/v0.1.0
