# The heartbeat

What the coordinating session does at every wake-up: the heartbeat's own firing, a helper's message, a finished job.
The heartbeat is a scheduled task (cloud sessions) or `/loop` or a cron entry (local CLI) that sends the prompt in
`templates/heartbeat-prompt.md` into the coordinating session; its schedule is `heartbeat.cron` in tod.config.json
(playbook §4, Running sessions). `<tod>` below is your Tod folder: `tod` unless adopt.py ran with `--dir`.

## The lane check

1. **Heal first.** `python3 <tod>/tools/harness/hlog.py heal`. If a harness change since the last good state broke the
   self-test, heal undoes that change alone and pushes; any other failure goes on the handoff.
2. **Run the lane check.** `python3 <tod>/tools/tod/lanes.py`. Read its output top to bottom and act on each flag in the
   same turn: IDLE LANES starts the next ready item, HANDOFF STALE rewrites the handoff, TIER BELOW DIFF re-briefs the
   helper, MOVE TO A CHILD stops the rig here and runs it on a child. A flag is never left for the next heartbeat.
3. **Poll each child session it lists.** `get_session` for its state and cost; `list_events` for its last messages when
   it has gone quiet (on a local CLI: the helper's pushed branch and report). A ready or done line starts the next step
   for that track (review, assembly, gate, ship).
   - On a done line: read the helper's cost from its session (reports carry none), then
     `python3 <tod>/tools/tod/tod_event.py done <Name> …` writes the archive line, Tod's tripwire row and the lane row's
     removal. Check the report ends with its CHECKS line (`lanes.py` prints REPORT WITHOUT CHECKS LINE).
   - Run Tod's post-run tripwire on each commit after the helper's own run that changes an app line, an assertion, a test
     helper or a check tool; a late commit that changes none of those is read by hand and logged.
4. **Answer the seven closing questions** the lane check prints:
   1. Anything ready to merge or ship?
   2. A lane free and a ready item whose prerequisites are met? Start it.
   3. A stall or overtime? Stop it and re-brief.
   4. Owner questions? Ask them together; other lanes go on.
   5. Handoff rewritten, its checks silent, one status line with costs sent? Each number taken from a helper's message
      before its report marked unchecked?
   6. Something will wake Tod: a job, a child check, the heartbeat, or on a quiet hour the owner, with the heartbeat
      paused?
   7. Lessons since the last check (a mistake, a failed command or deploy, a surprise, an owner correction)? Class-sweep
      each, then turn it into a rule, template or script change now, with a retro line.
5. **Rewrite the handoff** (`.scratch/HANDOFF.md`) from the current state; never patch it. Set **Last updated** from
   `date -u`. Commit and push it.

## The quiet pause

`lanes.py` ends its state with one line: `== QUIET:` when nothing runs and nothing changed since the handoff's last
commit, or `== NOT QUIET: <reasons>`. Heal's own good-state commit doesn't count as a change: heal runs first every
heartbeat, and its commit would otherwise keep every quiet hour from reading as quiet.

On QUIET, with nothing ready to ship and no wake-up scheduled:
1. Restamp the handoff's **Last updated** line from `date -u`; change nothing else.
2. Write `- Heartbeat paused since HH:MM UTC` in its "This machine" section.
3. Commit with a subject starting "Quiet heartbeat" (the lane check reads it) and push.
4. Turn the heartbeat off: `update_trigger` with the id from "This machine", `enabled: false` (local: stop the `/loop`
   or comment out the cron entry).
5. End the turn.

Any wake but the heartbeat's own (the owner's message, a page comment, a compaction, a new session) turns the heartbeat
back on first (`enabled: true`, or restart the loop), before anything else, and drops the "Heartbeat paused" line at the next rewrite.

Never paused while a helper, agent, workflow or wake-up runs. `lanes.py` names a pause and flags a helper started while
the heartbeat is off.

On NOT QUIET: the lane check above, acting on each reason it names.
