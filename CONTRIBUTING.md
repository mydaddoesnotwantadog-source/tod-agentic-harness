# Contributing

## Report a miss

The most useful bug report is a check that stayed silent when it should have spoken: `lanes.py` printed nothing while
a lane sat idle, `tier.py` gave a diff the standard path when a trigger should have fired, the hook let a stale handoff
through. Open an issue with:

- the command and its full output;
- what it should have said, and why;
- the smallest repository or diff that shows it (a few commits in a fresh `git init` is ideal).

A check that speaks when it should not (a false flag) is a bug too. Say which flag and what made it wrong.

## Run the tests

Python 3.9+, Node 18+, git with a user name and e-mail set.

```sh
python3 -m unittest discover -s tests -p 'test_*.py'    # the tools
node --test tests/*.test.mjs                            # the examples
python3 -m unittest discover -s tests -p 'smoke_*.py'   # adopt into an empty repository, run every tool
python3 tools/harness/selftest.py                       # the harness as a whole
```

All four must pass before a pull request.

## Rules for a change

- **Every new check comes with a test that fails without it.** Run the test on the code before your change and see
  it fail. A test that cannot fail is the most common miss this harness has recorded.
- **Every new check gets a line in the docs:** the flag in [docs/playbook.md](docs/playbook.md) or
  [docs/config.md](docs/config.md), and the lesson behind it in [docs/lessons.md](docs/lessons.md).
- **A new config key** goes in `tools/harness/todconfig.py` with its default, and in `docs/config.md`.
- **Standard library only.** No third-party Python or Node packages in the tools.
- **Log harness changes** in the change log first: `python3 tools/harness/hlog.py begin "why" <paths>`. A change under
  `tools/harness/` or `tools/hooks/` is the core: `hlog.py begin` refuses it without `--owner "<why>"`. In a clone of Tod
  itself the log lives in `.scratch/`, which `.gitignore` leaves out: it stays your local record and never reaches a
  pull request (no hook is installed in Tod's own clone, so nothing asks for it at commit).

## Output style

Tool output is read by a busy session at every wake-up. Keep it terse:

- a flag in capitals, then the subject, then what to do: `== IDLE LANES: 3 of 4 builder lanes free: start a real fix`;
- one line per finding; no advice the flag does not need;
- silence means nothing to report, never "could not check": a check that cannot read its input says so in capitals.
