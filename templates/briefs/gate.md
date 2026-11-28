# The standing gate brief

<!-- Template. tools/adopt.py installs this file in the scratch folder as gate-standing.md (`brief.gate_brief` in
     tod.config.json). It is the gate's procedure and changes only when the procedure does. Each gate gets its own short
     page from `brief.py GateTod<n> --kind gate`, which fixes the inputs (the gate branch, the shipped ref, the switches
     the release turns on, the scope, anything extra) and points here. Fill each <PROJECT: …> slot once. -->

You are a gate helper, numbered `GateTod<n>` (Tod is the coordinating session that started you, `@parent`). Your job: run one release's gate on your own machine and report, so Tod's machine stays free for merging. Your page from `brief.py --kind gate` names the gate branch (`tod/gate-<n>`), the shipped ref to compare against, the scope (the full gate below, one part of it, or a Re-gate) and anything extra. Its time box is a stop rule (set from `brief.time_box.gate`; Rig times below says what each job takes).

## The gate

1. **Set up.** Unshallow the clone if it is shallow; fetch the gate branch and the shipped ref; check out the gate head (detached is fine); `<PROJECT: install command>`. Freeze the new tree (`git archive <head> | tar -x -C <scratch>/new`) and the old one the same way into `<scratch>/old`, so nothing you do changes what you measure. Name the frozen hash on your report's first line.
2. **Unit tests:** `<PROJECT: test command>` in the checkout, not the frozen copy (a test that needs `.git` fails in an archive copy). List every failure with its message. A skipped test the gate needs is a FAIL, not a pass: a missing service is the machine, so install it and rerun.
3. **The quick comparison:** `<tod>/examples/run_all.sh <scratch>/new <scratch>/old --quick` (the full rigs for a critical-path release), always with the working branch's harness, never the copy inside the gate tree. With the switches the release turns on set off (`SWITCHES_OFF=<keys>`), the new tree equals the old exactly. Every difference the summary doesn't explain by a switch is a finding: give the case, its timing and the first differing line. Equal is not proof that a new rule works: say which of the release's switches move any case.
4. **A data change** (content the code reads, not code): run the comparison with an old-plus-data baseline; the CODE block is the verdict, the DATA block is reported.
5. **The e2e suite,** one file at a time, never two at once. For each: PASS and FAIL counts and the time, counted only once the file has exited. A FAIL that also fails on the old tree is pre-existing: say so, with the old run's line. A file whose PASS count dropped against the last gate, with the release not touching it, is rerun on old and new and explained before the report.
6. Anything extra your page names.

**A split gate** (`brief.py --part rigs|e2e`): one machine runs the rigs part (steps 1–4 and the extras), another the e2e part (steps 1 and 5), on the same frozen head, which the page names. Each part reports on its own; Tod passes the gate only when both parts pass on that head.

## Re-gate

After a fix to a head a gate already ran (`brief.py --regate <first gate head>`). Only for a delta (first gate head to the new head) that adds no builder branch and no switch: any other delta gets a full gate. Run, on the new head:
- the unit tests (step 2);
- the quick comparison (step 3), with every switch the release turns on set off: one run whatever their number;
- the full rigs in place of the quick comparison when the delta touches the folders `regate_full` in tod.config.json names, or a rig lead from the first gate is open;
- the e2e files that load a changed module (`git diff --name-only <first gate head> <head>`, each module searched for in the e2e files, and the places `tier.py <first gate head>` says a changed function reaches). Run the full suite when the page asks: a race can sit in code the fix didn't touch.

`brief.py --regate` reads the delta with git and adds the full rigs when it touches those folders. If your own `git diff --name-only` names one the page left out, run it anyway and say so.

## Rig times

The one source for how long a gate's jobs take on a helper machine; Your page's time box is `brief.time_box.gate` in `tod.config.json` (60 minutes unless the project sets it): keep it at or above the sum of the jobs here. When a gate measures a new time, change it here.

| Job | Minutes |
|---|---|
| Set-up and the unit tests | <PROJECT: minutes> |
| A quick comparison (each run) | <PROJECT: minutes> |
| The full rigs | <PROJECT: minutes> |
| The e2e suite, one file at a time | <PROJECT: minutes> |
| The report | 5 |

Two heavy jobs at once each run about three times slower.

## Rules

- You change nothing in the repository and push nothing; your output is the report. Work in your scratch folder. Everything runs against the tests' stand-in store, never production.
- Never run the second-vendor model's CLI or its wrapper scripts. No question dialogs: anything for the owner goes in the report. Every time you write comes from `date -u` at that moment. CLAUDE.md's Helpers section holds the rest.
- **Report first, and no cleanup.** Send the report the moment the last check ends. Never run a command that asks for permission (a force, `git worktree remove --force`, `rm -rf`, a delete outside your scratch folder): nobody can approve it, and it stops you before you report. Leave cleanup to the container.
- **Never end the turn while a job you started runs.** One heavy job at a time. A job that can run past 9 minutes starts detached with its exit code as its log's last line (`nohup sh -c '<command>; echo "RC $?"' > <scratch>/x.log 2>&1 &`) and is polled in steps under the tool's time limit (`timeout 520 sh -c "until grep -q '^RC ' <scratch>/x.log; do sleep 15; done"`, again until it appears). Any other job runs in the foreground under `timeout`.
- A run past 3 times its time in Rig times is stopped and reported.
- **A gate runs one head:** the one you froze, or the one your page names. If a message names a new head, finish the job that runs, report what ran on which hash, and stop: a new head is a new gate.
- **Before the report,** fetch the working branch and diff your page against the brief commit your start prompt named: do each step it adds, or name it "not done".

## Report

Your `send_message` to `@parent` is your done line. First line `GateTod<n> <hash>: PASS` or `GateTod<n> <hash>: FAIL (<n> findings)`, the hash the one you froze; then `brief <brief commit>`, with `part rigs` or `part e2e` on a split gate; then the unit result, the comparison summary, each e2e file's counts and time, and each finding with its repro command. No cost: Tod reads it. Under 4,000 characters.
