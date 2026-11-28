# tod.config.json

One file at the adopting repository's root holds every project value Tod's tools read. A key you leave out takes its
default. `python3 tools/harness/todconfig.py` prints the effective config; `--check` exits 1 and names an unknown key, a
wrong type or a broken file (a tool that meets one prints `== CONFIG: ...` and uses the default: it never reads a typo
as silence). Keys starting with `_` are comments. The file itself is a core harness path: it changes only with the
owner (`hlog.py begin ... --owner`).

Paths are relative to the repository root. A file list entry ending in `/` covers a folder; otherwise it is an exact
path or a glob (`app/*.css`).

## Branches

| Key | Default | What it is |
|---|---|---|
| `remote` | `origin` | The remote every ref is read from. |
| `working_branch` | `main` | Docs, tooling, briefs and the handoff live here. Helpers read briefs from it. |
| `ship_branch` | `main` | A push here ships. May equal `working_branch`; when it differs, `lanes.py` flags app files that reach the working branch ahead of a ship. |
| `side_branch_prefix` | `tod/` | Every helper's branch: `tod/<job>`. Turn deploys off for this pattern on a host that deploys every branch. |
| `gate_branch_prefix` | `tod/gate-` | A release's gate branch; never counted as a builder's. |
| `assembly_branch_prefix` | `tod/assembly-` | A release assembly's branch. |
| `ship_subject` | `(?:Release )?v\d+\.\d+\.\d+:` | Regex a ship commit's subject starts with. The seam check walks these. |
| `version` | `{"file": "package.json", "key": "version"}` | Where the shipped version is read, for the handoff's Production line. `null`: the line is checked by hash only. |

## State files

| Key | Default | What it is |
|---|---|---|
| `scratch` | `.scratch/tod` | Briefs (`<name>-brief.md`), reports (`<name>-report.md`), logs, the roadmap. Committed. |
| `handoff` | `.scratch/HANDOFF.md` | The coordinating session's state document (`templates/HANDOFF.md`). |
| `handoff_archive`, `tripwire_log`, `harness_log`, `ledger`, `owner_questions`, `owner_digest`, `roadmap`, `session_file`, `review_prompts` | under `scratch` | `handoff-archive.md`, `tripwire-log.md`, `harness-log.jsonl`, `ledger.md`, `owner-questions.md`, `owner-digest.md`, `roadmap.json`, `tod-session.txt`, `review-prompts/`. |
| `claude_md` | `CLAUDE.md` | The project instructions every session loads. |
| `claude_md_sections` | How to work, Helpers, Verification tiers | Headings the self-test requires in it. |
| `tod_md` | `TOD.md` | The coordinator-only rules (`templates/TOD.md`): read by the coordinating session at start and after each compaction. |
| `playbook` | Tod's `docs/playbook.md` | |
| `overview` | none | A page that must match the playbook (footer `Matches playbook: <hash>`, from `lanes.py --playbook-hash`). |

## Roles

| Key | Default | What it is |
|---|---|---|
| `helper_suffix` | `Tod` | Helpers are `<Job>Tod`. |
| `non_builder_helpers` | `["Gate", "Full"]` | Name prefixes that hold no builder lane. |
| `builder_lanes` | `4` | Child slots for builders; `lanes.py` prints IDLE LANES against it. |
| `heartbeat` | `{"cron": "7 * * * *", "handoff_stale_minutes": 75}` | The heartbeat's schedule (the scheduled task is created by the coordinating session, not by a tool) and when the handoff reads as stale. |
| `models` | coordinator `fable`, helper `default`, helper_large `fable`, tripwire `sonnet`, pre_ship_review `fable` | The model per role, as the Agent tool's aliases. Read by `lanes.py`'s tripwire line; the rules are in CLAUDE.md. |
| `commit_trailer` | none | Appended to the tools' own commits (heal, undo); `{session}` is the session file's line. When set, `assemble_merge.py` refuses a message without a `Co-Authored-By:` line. |

## The app

| Key | Default | What it is |
|---|---|---|
| `app_files` | `["src/"]` | What ships to users. Drives `tier.py`, the seam check and the merge check. Set this first. |
| `ship_only_files` | `[]` | Extra paths that reach the working branch only with a ship (lockfiles, manifests). |
| `commands` | `install` `npm ci`, `test` `npm test`, others empty | `install`, `test`, `e2e`, `compare`, `compare_quick`, `ship` (the ship tool slot: version bump, stamp, tests), `harness_tests` (a project check the self-test also runs: a deploy config's test, for one). Written into briefs and messages. |
| `lockfile` | `package-lock.json` and its installed marker | `lanes.py` prints INSTALL OWED when the installed marker is older. `null`: no check. |
| `heavy_job_pattern` | `run_all\.sh\|\.e2e\.\|npm run e2e` | Regex of a rig or e2e process; one on the coordinator's machine prints MOVE TO A CHILD. |
| `merge_resolvers` | `{}` | `{path: command}`: at a release assembly, a conflicted file's resolver (a build stamp's tool); rc 0 means resolved. |

## `tier`: what tier.py reads

| Key | Default | What it is |
|---|---|---|
| `code` | `app_files` | Where call sites, classes and constants are looked up for the reach trigger. |
| `tests`, `e2e` | `tests/`, `tests/e2e` | Test files (the tests trigger); e2e waits and timeouts fire it too. |
| `rig` | `[]` | Comparison rig folders. A change there is a standard-path change; `lanes.py` flags rig files that live only on a side branch. |
| `registry` | none | The switch registry (`examples/switches.mjs` is the pattern). Needed for `brief.py --switch`, the switch trigger's key list, REGISTRY MISSING and SWITCH KEY REPEATED. |
| `config_file` | none | The app's settings file, where a switch's default lives. |
| `switch_marker` | `\(switch [A-Z]` | Regex of a comment marking a settings line as a switch. |
| `switch_files` | `[]` | Other files whose `key: true|false` lines are switch defaults (`switch_defaults.py`). |
| `layout_files` | `[]` | Any change here fires the layout trigger. |
| `layout_exempt` | `[]` | Folders already covered by `layout_files`, skipped by the line-level layout check. |
| `markup` | `[]` | HTML files holding inline style rules. |
| `main_screen` | none | Regex of selectors or paths of the screen where newly shown text needs a look (a lead, not a fire). |
| `formatter_prefix` | `fmt` | A changed function with this prefix draws text into a box (layout). |
| `stamp` | none | `{"file": ..., "line": regex}`: a build stamp line that is never a change. |

`tier.py`'s code heuristics (functions, tables, CSS rules, DOM controls) read JavaScript, HTML and CSS. On another
stack the path-level triggers still work (layout files, tests, the registry, rigs); reach and what's-drawn need a port.

## `brief`: what brief.py writes

| Key | Default | What it is |
|---|---|---|
| `paths` | critical: "the critical path"; server, ui: "server and UI" | The words for `--path`. |
| `time_box` | builder 90, gate 60, measure 60, docs 45, harness 60 | Minutes; a stop rule, never a target. |
| `second_vendor_cli` | none | The command a helper must never run (the second vendor's CLI), named in every brief. |
| `never_production` | a generic line | The stand-in-store rule written into non-critical builder briefs. |
| `checks` | empty | Extra check lines per `builder`, `critical`, `ui`, `measure`: the project's own lessons. |
| `layout_viewports` | none | The sizes a UI brief's layout check names. |
| `gate_brief` | `<scratch>/gate-standing.md` | The standing gate brief; `adopt.py` writes it from `templates/briefs/gate.md`. |
| `regate_full` | `[]` | App paths whose change makes a re-gate (`brief.py --regate`) owe the full rigs, not the quick comparison. |

## `red_team`

| Key | Default | What it is |
|---|---|---|
| `prompt_days` | `3` | An open review prompt older than this is stale. |
| `prompts_owed_hours` | `48` | A builder branch merged within this window with no prompt naming it prints REVIEW PROMPT OWED (only when the `review_prompts` folder exists). |

## `harness`: what the change log guards

| Key | Default | What it is |
|---|---|---|
| `core` | Tod's `tools/harness/`, `tools/hooks/`, `tod.config.json`, `.claude/settings.json` | Changes only while the owner is watching (`--owner`). Add the deploy config and the ship tool. |
| `logged` | `CLAUDE.md`, `TOD.md` and the rest of Tod's folder | Every change is logged before it is made (`hlog.py begin "why" <paths>`); the hook refuses a commit without its entry. Add the comparison rigs. |

## Environment

`TOD_REPO=<dir>` points the tools at another repository (tests, a stand-in). `TOD_ROLE=tod|child` tells
`compact_digest.py` which session it is in. `WORKING_BRANCH`, `BRIEF_REF` override one run.
