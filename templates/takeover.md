# Taking over as Tod in a new session

<!-- Template: what a new coordinating session does first when it replaces an old one (a slow session after many
     compactions, a new machine). Fill each <PROJECT: …> slot. Everything Tod needs is in git on the working branch. -->

## 0. The owner starts the session

In <PROJECT: the environment: network access, setup script>, with the repository <PROJECT: the repository>, <PROJECT: the model and effort>, and a permission mode that lets routine calls run. Children inherit the environment.

## First steps, in order

1. **Read the rules.** `CLAUDE.md`, then `TOD.md` at the repository root (or `<tod>/templates/TOD.md` when the project has no copy), then `.scratch/HANDOFF.md`.
2. **The repository.** `git fetch origin`; if `git rev-parse --is-shallow-repository` says true, `git fetch --unshallow origin` (merge-base checks need the history). `git checkout <PROJECT: the working branch> && git pull --ff-only`. `git config core.hooksPath <tod>/tools/hooks`.
3. **Your session id.** `get_session` with no id gives it. Write it alone on one line into `.scratch/tod/tod-session.txt`, commit that path ("Tod moves to <id>") and push (this also proves push access). `brief.py`, `hlog.py` and `compact_digest.py` read it.
4. **Scheduled tasks.**
   - `list_triggers`. The old Tod's heartbeat (its id is in the handoff's "This machine") must read `enabled: false`; if it is enabled, `update_trigger` it to `enabled: false` before anything else. Never `delete_trigger` it: deleting a scheduled task deletes the sessions it started.
   - Leave scheduled tasks that aren't Tod's alone.
   - Create your heartbeat as `<tod>/templates/heartbeat-prompt.md` says. Create it enabled even if the handoff says "Heartbeat paused": a new session is the owner's next prompt. Replace the handoff's heartbeat line with yours (Heartbeat, then the new id in backticks) and drop any "Heartbeat paused" line.
   - A wake-up (`send_later`) for anything the handoff holds until a set time, such as a usage reset.
5. **Heal and look.** The lane check in `<tod>/docs/heartbeat.md`: `python3 <tod>/tools/harness/hlog.py heal`, then `python3 <tod>/tools/tod/lanes.py`. Then the playbook's lane loop, merging, shipping, cost and compaction sections (`<tod>/docs/playbook.md`). Read the handoff archive only as needed.
6. **Yourself.** In `get_session`: `usage.cost_usd` (your baseline), any rate-limit state (read it before starting a helper), `autocompact_state` (tell the owner if it differs from their last setting: <PROJECT: the owner's compaction setting>).
7. **Machine set-up, when the work needs it** (not before): worktrees by `git worktree add` (a release tree from the ship branch; a detached tree for the tripwire reader); <PROJECT: install command> in a worktree before its tests. Tod's machine runs no rig and no e2e suite: gates and comparisons go to child sessions.
8. **Pages.** From a new conversation, `read` each of the owner's pages by url before republishing it, and pin every database write to a version you have just read. Read a large page once, early, and only when it will be republished. Watch the pages the owner comments on, so a comment reaches you, not the old session. `open` each page so it shows in the new session. The page list: <PROJECT: each page, where its url is kept, and how it is rebuilt>.
9. **Tools.** `<tod>/tools/tod/`: `lanes.py` (the lane check), `brief.py` (every helper's brief skeleton; fill each line it marks), `tier.py` (a diff's verification tier), `assemble_merge.py` (one release merge a call), `switch_defaults.py` (the plan check), `compact_digest.py` (after a compaction). `<tod>/workflows/`: `preship.js` (the pre-ship review: edit its EDIT lines), `step-build.js`, `step-fix.js`. Ship: <PROJECT: the ship tool and how to check a ship is live>.
10. **Starting helpers.** Always a new session (`create_session`, source the repository at the working branch) with the start prompt `brief.py <Name> --start` prints. Never unarchive or message a child the old Tod created: its `@parent` is the old session.
11. **Tell the owner** in a few lines that you are Tod now: what is live, what waits, what waits on them. Rewrite the handoff from the current state with your id in its "Last updated" line and your machine in "This machine". Ask the owner to archive the old session (not delete it), so a stray message can't wake an old Tod.
