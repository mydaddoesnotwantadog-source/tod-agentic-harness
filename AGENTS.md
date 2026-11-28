# AGENTS.md

Working on this repository: see [Working on Tod itself](#working-on-tod-itself). Asked to adopt Tod in another
repository: follow steps 1–7.

If this file sits in `tod/` of a repository, step 1 is done. Check whether the rest is:

```sh
git log --oneline -1 -- tod.config.json      # empty: the adoption is not committed yet
grep -n '<PROJECT:' CLAUDE.md TOD.md         # any line: a slot is still open
```

If either prints what its comment says, continue at step 2. Otherwise Tod is adopted: see `CLAUDE.md` and `TOD.md` at
the repository root, and [Upgrading Tod](#upgrading-tod) to take a newer release.

Follow the steps in order. Where a step needs a fact about the project, ask the human; never guess one.

## Prerequisites

- git, with the target repository checked out at its top level.
- Python 3.9 or newer (the tools use the standard library only).
- Node 18 or newer (`.js` syntax checks, the workflow templates, the examples).

## 1. Copy Tod in

From a clone of this repository:

```sh
python3 tools/adopt.py <repo>              # options: --dir <folder> (default tod), --no-hook
```

It overwrites nothing. A file that already exists is kept and reported as `kept`. It:

1. copies this folder to `<repo>/tod/` (not `.git`, `.github`, caches or the maintainers' publishing notes);
2. writes `tod.config.json` from `tod.config.example.json`, with `working_branch` and `ship_branch` set to the
   repository's default branch, and prints what it chose;
3. writes `CLAUDE.md` (rules for every session) and `TOD.md` (the coordinating session's own rules) from `templates/`.
   When the repository already has a `CLAUDE.md`, it keeps every line of it and appends the sections it lacks of
   `## How to work`, `## Helpers` and `## Verification tiers` from `tod/templates/CLAUDE.md` (`merged` in its output):
   fill their slots in step 3, and move them where they read best;
4. writes the handoff (`.scratch/HANDOFF.md`), the tripwire log, the ledger, the owner-questions file and the standing
   gate brief (`.scratch/tod/gate-standing.md`, from `templates/briefs/gate.md`);
5. adds `merge=union` lines for the two append-only logs to `.gitattributes`;
6. sets `git config core.hooksPath tod/tools/hooks`. When the repository already has active hooks in `.git/hooks` or
   a `core.hooksPath`, it installs nothing and prints how to call `tod/tools/hooks/pre-commit` from the existing hook:
   do that before step 5;
7. logs the adoption in the harness change log and stages the log (`.scratch/tod/harness-log.jsonl`), so the hook
   lets the adopting commit through.

`core.hooksPath` is per checkout: run `git config core.hooksPath tod/tools/hooks` again in each clone and worktree.

## 2. Fill tod.config.json

Every key and its default: [docs/config.md](docs/config.md). Set these first:

- `app_files`: what ships to users (folders end in `/`, or globs). `tier.py`, the seam check and the merge check read it.
- `working_branch`, `ship_branch`, `side_branch_prefix`: where docs live, where a push ships, the helpers' branches.
  adopt.py sets both to the default branch. When a push to the ship branch deploys, ask the human for a separate
  working branch (briefs, the handoff and docs go there), create it and push it.
- `commands`: `install`, `test`, then `e2e`, `compare`, `compare_quick`, `ship` as the project has them. Leave a slot
  empty rather than inventing a command.
- `lockfile` and `version`: set to `null` when the project has no `package-lock.json` or no `package.json` version.

Then:

```sh
python3 tod/tools/harness/todconfig.py --check     # exit 1 names each unknown key, wrong type or broken file
python3 tod/tools/harness/todconfig.py             # prints the effective config
```

## 3. Fill the PROJECT slots

`CLAUDE.md` and `TOD.md` hold `<PROJECT: ...>` slots: the product, its users, what is risky, the budget, who approves
what. Ask the human for each one. Do not fill a slot from the code alone, and do not leave one with placeholder text.
List the open slots with:

```sh
grep -n '<PROJECT:' CLAUDE.md TOD.md
```

## 4. Rewrite the handoff

`.scratch/HANDOFF.md` is the coordinating session's state. Rewrite it from the real state: branches, what is running,
open decisions. The hook checks it against git and the clock at commit, so a stale timestamp or a wrong hash fails.

## 5. The first commit

The hook refuses the adopting commit when the handoff's "Last updated" stamp is over 20 minutes old, or its Production
line disagrees with the ship branch. Asking the human about every slot takes longer than that, so restamp just before
committing:

```sh
python3 tod/tools/adopt.py <repo> --restamp     # rewrites those two lines from the clock and git; nothing else
git add tod tod.config.json CLAUDE.md TOD.md .scratch .gitattributes
git commit -m "Adopt Tod"
```

Add those paths only (adopt.py prints the same line), never `git add -A`: it would sweep in untracked files such as a
`.env` or build output. The hook must pass. If it refuses, read its message and fix the cause. Never use
`--no-verify`.

If the adoption was committed before steps 2 to 4, the hook refuses the commit of those edits until they are logged.
`tod.config.json` is core, so the human's go-ahead goes in the entry:
`python3 tod/tools/harness/hlog.py begin "Fill the project values" CLAUDE.md TOD.md tod.config.json --owner "<their words>"`.

## 6. Check it works

```sh
python3 tod/tools/harness/selftest.py      # config, syntax, lanes, hook, CLAUDE.md, the tools' tests; ends "selftest: ok"
python3 tod/tools/harness/hlog.py heal     # records the first good state (and commits the log)
python3 tod/tools/tod/lanes.py             # the first lane check
```

Each `== FLAGS IN CAPITALS` line in the lane check says what is wrong and what to do. On a fresh adoption expect only
flags about missing state (no helpers yet, nothing ready to start).

## 7. Start the first helper

```sh
python3 tod/tools/tod/brief.py FixTod --kind builder --path ui --base origin/main
```

- `--kind`: `builder`, `gate`, `measure`, `docs` or `harness`.
- `--path` (builder): `critical` (the default), `server` or `ui`. Picks the review lens and checks.
- `--base`: the ref the builder branches from and is compared against. Required for a builder.
- `--tier fast --shape flip|removal`: only for a reviewed switch flipped on, or dead code removed.
- `--parent <session id>`: the coordinating session's id, which the start prompt gives the helper as `@parent`. It
  defaults to the one line in `.scratch/tod/tod-session.txt` (config key `session_file`). With neither, the start
  prompt holds a placeholder for it, and `--start` refuses the placeholder: write the id to that file, or pass
  `--parent`.
- The name must be `<Job>Tod`, optionally numbered. The branch defaults to `tod/<job>`.
- A gate is numbered and needs a branch and the shipped ref:
  `python3 tod/tools/tod/brief.py GateTod1 --kind gate --branch tod/gate-1 --old origin/main`. It follows the standing
  gate brief, `.scratch/tod/gate-standing.md`.

It writes `.scratch/tod/fixtod-brief.md`. Then:

1. Replace every `TOD:` line with the real content: why, the steps, the reviewer's lens, the stop rule.
2. Commit and push the brief (and `.scratch/tod/switch-reservations.json` if `--switch` reserved keys).
3. `python3 tod/tools/tod/brief.py FixTod --start` prints the start prompt, with the brief's commit read from git. It
   refuses while a `TOD:` line is unfilled or the brief is not on the working branch.
4. Start the helper session with that prompt ([Running sessions](#running-sessions)).

A builder sends `<Name> ready: <branch> <hash>, tripwire run: <n> leads, <m> fixed` when its diff is complete, and
every helper ends with `<Name> done: <branch>, <report> <head hash>, brief <brief commit>`. The coordinator reads the
helper's cost itself.

## Running sessions

Tod's loop needs three things: start a helper session, read its lines, and wake the coordinator on a schedule.

- **Claude Code cloud sessions.** The coordinator starts each helper as a child session with the start prompt that
  `brief.py <Name> --start` prints, polls it, and reads its ready and done lines as messages. The heartbeat is a
  scheduled task whose prompt is [templates/heartbeat-prompt.md](templates/heartbeat-prompt.md)'s.
- **The local CLI only.** One `git worktree` per helper, with a second `claude` started in it on the same start prompt.
  The helper pushes its branch; the coordinator reads the done line from the report on that branch. The heartbeat is
  `/loop`, or a cron entry that starts `claude -p` with the heartbeat prompt.

Either way, subagents (the Agent tool) run reviews and tripwires inside a session.

## Upgrading Tod

On a branch, in the adopted repository:

```sh
python3 tod/tools/harness/hlog.py begin "Upgrade Tod to <version>" tod/ --owner "<the human's go-ahead>"
git clone --depth 1 --branch v<version> https://github.com/mydaddoesnotwantadog-source/tod-agentic-harness <new>
diff -ru -x .git -x .github -x __pycache__ tod <new>      # the release's changes and your local edits under tod/
git -C <new> archive HEAD -- . ':!.github' | tar -x -C tod
```

Put back each local edit the diff showed, and delete any file the release removed. When `tod/templates/CLAUDE.md` or
`TOD.md` changed, merge the change into the root copies (log those paths too). Then run
`python3 tod/tools/harness/selftest.py`, rewrite the handoff's "Last updated" line, and commit with explicit paths:
`git add tod CLAUDE.md TOD.md .scratch && git commit -m "Upgrade Tod to <version>"`. The upgrade touches the core,
so the human gives the go-ahead while watching.

## Do not

- Edit `tod/tools/harness/`, `tod/tools/hooks/`, `tod.config.json` or `.claude/settings.json` without the human
  watching. They are the core. Log each core change with `hlog.py begin "why" <paths> --owner "<their words>"`.
- Bypass the hook (`--no-verify`, unsetting `core.hooksPath`).
- Change any other harness path (CLAUDE.md, TOD.md, Tod's folder) without first running
  `python3 tod/tools/harness/hlog.py begin "why" <paths>`.
- Run a second vendor's model CLI unattended. Write the prompt to a file for a person to paste.
- Push to the ship branch unless the human asked for a ship. The one exception: when `working_branch` is the ship
  branch, briefs, the handoff and docs go there too.
- Force push or rewrite history.

## Check your work

```sh
python3 tod/tools/harness/selftest.py
python3 tod/tools/tod/lanes.py
python3 tod/tools/tod/tier.py <base>       # the checks a diff owes, with what fired each
python3 tod/tools/tod/tally.py             # each check's runs and catches, from the reports' CHECKS lines and the tripwire log
```

`tod/tools/tod/tod_event.py done <Name> ...` does the coordinator's bookkeeping for a helper's done line in one call:
the handoff's lane table, its archive and the tripwire log (`--help` for its options).

## Working on Tod itself

In a clone of this repository:

```sh
python3 -m unittest discover -s tests -p 'test_*.py'    # the tools
node --test tests/*.test.mjs                            # the examples
python3 -m unittest discover -s tests -p 'smoke_*.py'   # adopt into an empty repository, run every tool
python3 tools/harness/selftest.py                       # the harness checks itself
```

Log a harness change before making it: `python3 tools/harness/hlog.py begin "why" <paths>`, with
`--owner "<why>"` for a change under `tools/harness/` or `tools/hooks/`. A new check comes with a test that fails
without it ([CONTRIBUTING.md](CONTRIBUTING.md)).
