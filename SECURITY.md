# Security

## What Tod runs

- Local Python and Node scripts, standard library only.
- `git`, in the repository it was adopted in: mostly reads. Three tools write: `hlog.py undo` and `hlog.py heal`
  commit their own undo (`heal` also pushes it to the working branch), and `assemble_merge.py` makes one merge commit
  per call.
- No network calls of its own beyond `git push` in `heal`. No telemetry. No third-party packages.
- A pre-commit hook (`tools/hooks/pre-commit`), installed by `adopt.py` through `git config core.hooksPath`. It refuses
  an unlogged harness change and a handoff that contradicts git or the clock.

The core paths (`tools/harness/`, `tools/hooks/`, `tod.config.json`, `.claude/settings.json` by default; set in
`harness.core`) change only with the owner's say, logged with `hlog.py begin ... --owner`. Treat a change to them in a
pull request with the same care as a change to CI.

Tod does not start sessions, call model APIs or hold credentials. The session mechanics (child sessions, scheduled
wake-ups) belong to the agent platform and its permission settings.

## Report a vulnerability

Use GitHub's private vulnerability reporting on this repository (the Security tab, "Report a vulnerability"). Do not
open a public issue for a security problem. Include the affected file, the steps to reproduce and the impact.
