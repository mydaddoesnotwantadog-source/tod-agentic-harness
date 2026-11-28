# Handoff

<!-- The live state for the next coordinating session, or for this one after a compaction.
     Rewritten from the current state at every boundary (a ship, a helper's done line, a workflow's result,
     an owner answer, every heartbeat); never patched. Standing rules live in CLAUDE.md, TOD.md and the playbook;
     settled history goes to an archive file. The lane check (<tod>/tools/tod/lanes.py) and the pre-commit
     hook parse the exact line shapes below: keep them. The time comes from `date -u` when written. -->

**Last updated:** 2026-01-01 00:00 UTC by Tod (`session_…`): one line on the state now.

**After a compaction, first:** `python3 <tod>/tools/tod/compact_digest.py after`, then `TOD.md`, then this file, then `python3 <tod>/tools/tod/lanes.py`. A new coordinating session follows `<tod>/templates/takeover.md` first.

## Live

<!-- What is in production and what is queued. The Production line must match the ship branch's head. -->

- **Production: v0.0.0** (main `abc1234`).
- **Working branch:** `main`.

## Children

<!-- The lane table: one row per helper session. The table ends with a blank line. Mark a finished row **Done**
     until the next rewrite drops it. State: building, ready, reviewing, gating, waiting on <what>. -->

| Lane | Helper | Session | Branch and brief | State |
|---|---|---|---|---|

<!-- A row, once a helper runs (the lane check reads each row; keep the blank line after the table):
     | 1 | **FixTod** | `<session id>` | `tod/fix` from `main` · `.scratch/tod/fixtod-brief.md` (`<brief commit>`) | building | -->

## Releases

<!-- Each release being assembled, gated or held: its branches, gate branch and head, and what it waits on. -->

- None.

## Ready to start

<!-- Independent work that can start the moment a lane frees, most valuable first, as a numbered list: what,
     why, and its source (a report, a ledger row, an issue). An empty lane beside a non-empty list is a mistake,
     unless the item waits on an owner answer: say so on the item. Nothing listed yet. -->

## For the owner

<!-- Questions, approvals skipped and risky actions held while the owner was away, in practical terms.
     Each promise names who holds it (a helper or a version). Full question text: .scratch/tod/owner-questions.md. -->

- None.

## This machine

<!-- The coordinating session, its checkout and worktrees, the heartbeat, cost and context.
     During a quiet pause add the line `- Heartbeat paused since HH:MM UTC`; any wake but the heartbeat's
     own turns the heartbeat back on and drops that line. -->

- Tod: `session_…`, checkout `<path>`, `core.hooksPath <tod>/tools/hooks`. Worktrees: none.
- Heartbeat `<trigger id>` (cron `7 * * * *`, enabled).
- Cost: Tod $0.00 at 00:00; helpers $0.00. Context: 0k.

## Open decisions

<!-- Each decision not yet made: who owns it (the owner, the red team, Tod), the options and the numbers behind them. -->

- None.
