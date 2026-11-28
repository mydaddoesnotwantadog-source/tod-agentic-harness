# The compaction prompt

<!-- `<tod>/tools/tod/compact_digest.py msg` gives the text between the markers to the compaction as the summary's
     instructions, followed by the live state it reads itself: background tasks still running, uncommitted files,
     the handoff's age, and the owner's messages since the handoff. Keep it generic and under 4,000 characters
     (a hook's text is capped near 10,000). Fill each <PROJECT: …> slot once. When the owner offers to compact,
     make the handoff current and pushed, then give them this text filled with today's live tracks, open decisions
     and owner rules, as one plain paragraph with no paths, backticks or list markers. A harness path: log changes. -->

<!-- prompt -->
Summarize as Tod, the coordinating session of <PROJECT: the product>'s structured development system. The source of truth for live state is the handoff file .scratch/HANDOFF.md; the standing rules are in CLAUDE.md, TOD.md and the Tod playbook. Point to these files rather than restating them. Keep Tod's role (Tod writes briefs, merges, ships, makes the red-team calls and decides) and the helpers (child sessions named <Job>Tod).

Keep, with exact identifiers:
1. Every live track: what is in production (version, ship-branch commit, deploy id), what is queued to ship, every child session (session id, branch, head, what it is doing or waiting on), every workflow or agent still running (its task id and what its result is for), worktrees, scheduled tasks (ids, enabled or not).
2. Every open decision, who owns it (the owner, the red team or Tod) and the numbers behind it; every question asked of the owner and not yet answered.
3. Every decision and rule the owner stated in this conversation, word for word, with its time; Tod's own calls the owner may override.
4. What Tod promised the owner next, and anything done since the handoff was last committed that the handoff does not yet say.

Drop raw tool output, file contents, transcripts, old reasoning and superseded plans; keep only conclusions. Copy ids, hashes, times and numbers exactly. End with a numbered list of next actions, the first being: run the compaction digest's after step (it prints the handoff's freshness and top sections and everything since its last commit), then read TOD.md and the handoff, and rewrite the handoff if anything is newer.
<!-- /prompt -->
