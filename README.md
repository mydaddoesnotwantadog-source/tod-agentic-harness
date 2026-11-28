<p align="center">
  <img src="assets/banner.svg" alt="Tod: an agentic development harness for Claude Code" width="820">
</p>

# Tod: an agentic development harness for Claude Code

<p align="center">
  <a href="https://github.com/mydaddoesnotwantadog-source/tod-agentic-harness/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/mydaddoesnotwantadog-source/tod-agentic-harness/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3b82f6"></a>
  <img alt="Built for Claude Code" src="https://img.shields.io/badge/built%20for-Claude%20Code-d97757">
  <img alt="Python 3.9+ and Node 18+, standard library only" src="https://img.shields.io/badge/deps-none%20(python%203.9%2B%2C%20node%2018%2B)-22c55e">
</p>

**Tod is an agentic development harness for Claude Code: multi-agent orchestration that lets several AI coding agents
build in parallel without shipping regressions.** One coordinating session (Tod) runs helper sessions and subagents on
their own branches, sizes the checks to each diff, compares every change against the shipped version, and keeps its
own state true across context compaction. It is for a solo developer or a small team who want an AI to run the
day-to-day of a real codebase and still trust what ships.

It is plain files: a playbook, a `CLAUDE.md` template, briefs, a handoff, and a dozen small scripts (Python and Node,
no dependencies) that turn each rule into something a script checks. It ran one product for three weeks before it was
extracted: 55 releases, about 300 helper sessions, one owner, the human who sets the goals and answers the questions
([case study](docs/case-study.md)). It grew up running a rally pacenote web app, where a late spoken call is a safety
bug and green tests were not enough.

## How it runs

Claude Code starts the helpers itself: cloud sessions, local git worktrees, or subagents. Tod supplies the rules, the
brief writer and the checks, run as plain scripts and a git hook; nothing runs as a daemon. You need Claude Code, git,
Python 3.9+ and Node 18+ (cloud sessions optional); the templates in [`workflows/`](workflows/) are scripts for Claude
Code's Workflow tool.

## Quick start

```sh
git clone https://github.com/mydaddoesnotwantadog-source/tod-agentic-harness tod-src
python3 tod-src/tools/adopt.py your-repo && cd your-repo
claude "Read tod/AGENTS.md and finish adopting Tod in this repository"
python3 tod/tools/harness/hlog.py heal
python3 tod/tools/tod/lanes.py
```

`adopt.py` copies Tod into `your-repo/tod/` and writes the config, the two instruction files and the handoff beside
it. It overwrites nothing: when `CLAUDE.md` already exists, it keeps your text and appends the three rule sections it
lacks (`## How to work`, `## Helpers`, `## Verification tiers`).

Claude Code then follows [AGENTS.md](AGENTS.md) steps 2 to 5: it sets your project's values in `tod.config.json`
([every key](docs/config.md)), asks you for each `<PROJECT: ...>` slot in `CLAUDE.md` and `TOD.md`, rewrites the
handoff, and ends with the adopting commit. To fill the values yourself instead, finish with the same two lines:

```sh
python3 tod/tools/adopt.py . --restamp
git add tod tod.config.json CLAUDE.md TOD.md .scratch .gitattributes && git commit -m "Adopt Tod"
```

The commit names its paths, so nothing else in your tree goes with it. `heal` runs the self-test (`selftest.py`: does
the harness work here?) and records the first good state; `lanes.py` is the lane check: what is running, stalled or
owed.

<p align="center">
  <img src="assets/compare.svg" alt="A real run of the toy comparison: 4 cases, 3 differ, each explained by a switch, 0 unexplained" width="714">
</p>

## Three ideas

1. **Every new rule ships behind a switch the comparison can turn off.** A switch is a named on/off setting around
   the new code. With every switch off, the new tree equals the shipped one exactly. Each remaining difference is
   explained by a switch, or it is a bug. Try it: `bash examples/run_all.sh examples/toy/new examples/toy/old`.
2. **Checks follow the shape and reach of a diff, never its size.** `tier.py` prints what fired; a helper raises its
   tier, never lowers it.
3. **What the coordinator writes is true when it is written.** State is rewritten, never patched; checked against
   git at commit; and every correction becomes a check ([36 of them](docs/lessons.md)).

## The loop

```mermaid
flowchart TD
    O([Owner]) -- "goals, answers" --> T
    T["Tod: the coordinating session<br/>handoff · roadmap · lane check"] -- "brief.py: one brief per track" --> H
    subgraph H["Helpers: each on its own machine and branch"]
        B["Build behind a switch"] --> TI["tier.py: which checks this diff owes"]
        TI --> C["Tests · comparison against the shipped version<br/>one reviewer · the helper's own tripwire"]
        C --> R["Report + ready line"]
    end
    R --> A["Assembly: one branch per merge"]
    A --> G["Gate on a child machine:<br/>tests · comparison · e2e"]
    G --> P["Pre-ship review;<br/>a tripwire where two branches meet"]
    P -- "findings" --> H
    P -- "clean" --> S([Ship])
    S --> T
    HB(["Heartbeat"]) -- "heal, then the lane check" --> T
    T -- "every lesson becomes a check" --> L[("Lessons")]
```

## Meet the Tods

<img src="assets/logo.svg" alt="" width="64" align="right">

Helpers are named for their job. The name is the whole org chart.

| Who | Job |
|---|---|
| **Tod** | The coordinator. Talks to the owner, writes briefs, merges, ships, keeps the handoff true. Builds nothing itself. |
| **`<Job>Tod`** (FixTod, StageTod …) | A builder. One track, one branch, one brief; ends with a report and a done line. |
| **GateTod** | Runs on a child machine (a session other than the coordinator's). Freezes a release and the shipped version, runs tests, the comparison and e2e, answers PASS or FAIL. Changes nothing. |
| **The reviewer** | A subagent with one lens. Checks that each new test fails on the base (the commit the helper branched from), and re-measures any number meant for the owner. |
| **The tripwire** | A Claude Sonnet subagent reading the diff cold. Leads, never verdicts; never a gate. About a minute a run. |
| **The pre-ship reviewer** | A large model on the merged release; each serious finding faces two refuters before anyone acts on it. |
| **The heartbeat** | A scheduled wake-up: self-heal the harness, run the lane check, pause itself when nothing at all is happening. |

## Tod in numbers

From the project it grew in ([how each was counted](docs/case-study.md)). One project, one owner: evidence, not a benchmark.

| Shipping | Checking |
|---|---|
| **55** releases in under three weeks | **394** tripwire runs logged, **111** recording a fix |
| **286** helper briefs written | **11 of 12** small "isolated" fixes where the reviewer still found a real defect |
| **$5.96** median helper session (n = 203 with a recorded cost; list price) | **10 of 13** layout patches where the size probe found a regression |
| **816** logged changes to the harness itself | **1** automatic self-heal undo |

<p align="center">
  <img src="assets/lanes.svg" alt="The lane check's first run in a freshly adopted repository, trimmed" width="760">
  <br><sub>The lane check right after adopting, trimmed: an empty lane table, and the flags of a repository with no remote yet.</sub>
</p>

## What is in the box

| Piece | What it does |
|---|---|
| [playbook.md](docs/playbook.md) | The rules: process by risk, the step loop, the comparison harness, running agents, the red team. |
| [CLAUDE.md](templates/CLAUDE.md), [TOD.md](templates/TOD.md) | What every session loads, and what only the coordinator needs. Split so a helper's context stays small. |
| [templates/](templates/) | The handoff, five briefs, takeover, the compaction prompt, the heartbeat prompt, the ledger, the tripwire log, owner questions. |
| [lanes.py](tools/tod/lanes.py) | The lane check. About 30 flags, each from a real miss: IDLE LANES, HANDOFF STALE, TIER BELOW DIFF, SEAM (two branches touching the same module), BRIEF WITHOUT TRIPWIRE, ROADMAP STEP STUCK, QUIET. |
| [tier.py](tools/tod/tier.py) | Reads a diff, prints the verification it owes and what fired each trigger: reach, layout, what's drawn, tests, switch. |
| [brief.py](tools/tod/brief.py) | Writes a helper's brief with every fixed line, reserves switch keys, prints the start prompt with the brief's commit from git. |
| [assemble_merge.py](tools/tod/assemble_merge.py) | One release-assembly merge per call; flags a partly merged branch and a switch missing from the registry. |
| [compact_digest.py](tools/tod/compact_digest.py) | What to carry through a context compaction, and what happened since the handoff, read from the transcript. |
| [hlog.py](tools/harness/hlog.py) | The harness change log: logged before changed, the core only with the owner, `heal` undoes what broke the self-test. |
| [pre-commit](tools/hooks/pre-commit) | Refuses an unlogged harness change, and a handoff that contradicts git or the clock. |
| [workflows/](workflows/) | Scripts for Claude Code's Workflow tool: a risky step, its fix round, the pre-ship review. |
| [tripwire.md](prompts/tripwire.md) | The tripwire's prompt. |
| [examples/](examples/) | The switch registry and the comparison against the shipped version, small and runnable. |

Also in `tools/tod/`: `questions_check.py` (a number for the owner says who else measured it), `switch_defaults.py`
(a release's on/off defaults against its plan), `prompts_stale.py`, `roadmap_push.py`, `watch_agents.py`.

## What each check caught

AI code review, sized to the diff, and what each kind found in practice:

| Check | Record |
|---|---|
| Comparison against the shipped version | Found every regression of the project's first big risky change; unit and end-to-end tests stayed green through all of them. |
| Independent reviewer | A real defect in 11 of 12 single-caller fixes and 19 of 27 shared ones, all 40 lines or fewer. |
| Layout probe | Regressions in 10 of 13 layout patches; the tripwire found none in 7 small ones. |
| Accessibility pass | Catches in 10 of 17 new-UI patches, 0 of 6 logic-only ones: owed only when something drawn changes. |
| Tripwire on each helper's diff | About half of 394 runs raised a lead. Most common catch: a test that cannot fail. |
| Tripwire on whole ship diffs | 0 real defects in 7: dropped, kept only at a seam, where two branches in one release touch the same module. |
| Pre-ship review | In one day, 6 of its 11 runs changed or held a release; it found 7 serious defects no builder's reviewer or tripwire had flagged. |
| Handoff check at commit | Refused a merge that would have silently rolled back the project instructions and deleted ten briefs. |

## FAQ

**How is this different from Claude Code's built-in subagents or other agent orchestrators?**
Tod does not start or schedule agents; Claude Code does that. Tod is the layer above: who gets which branch and brief,
which checks a diff owes, how a release is assembled and gated, and a handoff that stays true when the context is
compacted. Orchestrators move work between agents; Tod decides what has to be true before that work ships.

**What does it cost to run?**
From one project's logs, at list price: a reviewer about $1.20–3.40 a run, a tripwire about $0.37, and a median helper
session about $6. The scripts themselves cost nothing to run. The checks are sized to the diff so small patches stay cheap.

**Can it run unattended overnight, and can it push to production by itself?**
It can run unattended: the heartbeat wakes the coordinator, and while the owner is away the rules hold every risky or
hard-to-undo action for the owner's return. The harness guards itself: every change to a harness file is logged before
it is made, the commit hook refuses one that is not, the core paths change only with the owner present, and each
heartbeat runs a self-test and undoes the one change that broke it ([`hlog.py`](tools/harness/hlog.py)). It ships only
when the coordinator's rules allow it, after the gate and the pre-ship review; [`AGENTS.md`](AGENTS.md)'s Do-not list
says what an agent never does on its own.

**What do I need?**
Claude Code on any plan, git, Python 3.9+ and Node 18+. Cloud sessions are optional: helpers can run in local git
worktrees or as subagents.

**How do I run several Claude Code agents in parallel without them breaking each other's work?**
Give each one a branch, a brief and a machine of its own, and let only the coordinator merge. `brief.py` writes the
brief and reserves switch keys so two helpers never take the same one; `assemble_merge.py` merges one branch per call
and stops on a real conflict; `lanes.py` flags a helper that stalled or a branch only partly merged.
See [the playbook, §4](docs/playbook.md).

**How do I stop an AI agent shipping regressions?**
Compare against the shipped version, not only against tests. Every new behaviour goes behind a switch; with all
switches off the new tree must equal the old exactly ([`examples/`](examples/), [§3](docs/playbook.md)). Then size
the review to the diff with `tier.py`, and gate each release on a separate machine.

**How do I keep a long agent session alive across context compaction?**
Keep the state in a file, not in the context: [`templates/HANDOFF.md`](templates/HANDOFF.md), rewritten at every
boundary and checked against git by the commit hook. `compact_digest.py after` replays what happened since its last
commit from the transcript; [`templates/compact-prompt.md`](templates/compact-prompt.md) tells the summary what to keep.

**How much review does a small AI-written patch need?**
More than its size suggests: the reviewer found a real defect in 11 of 12 small single-caller fixes. Only two shapes
skip the reviewer (a reviewed switch flipped on, dead code removed). [Verification tiers](templates/CLAUDE.md).

**Can a cheaper model review a stronger model's code?**
As a tripwire, yes: a minute, a few cents, leads that are checked before anyone acts. It is never a gate, and it does
not replace the reviewer or the layout probe ([`prompts/tripwire.md`](prompts/tripwire.md)).

**Does it work with another stack?**
The scripts are plain Python and git and run anywhere. `tier.py`'s code heuristics read JavaScript, HTML and CSS;
other stacks get the path-level triggers.

## Docs

[Playbook](docs/playbook.md) · [Config](docs/config.md) · [Heartbeat](docs/heartbeat.md) ·
[Lessons](docs/lessons.md) · [Case study](docs/case-study.md) · [For coding agents](AGENTS.md) ·
[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

## Tests

```sh
python3 -m unittest discover -s tests -p 'test_*.py'    # the tools
node --test tests/*.test.mjs                            # the examples
python3 -m unittest discover -s tests -p 'smoke_*.py'   # adopt, run each tool
python3 tools/harness/selftest.py                       # the harness checks itself
```

Tested on Linux and macOS in CI; Windows needs Git Bash for the hook.

## License

MIT. See [LICENSE](LICENSE).
