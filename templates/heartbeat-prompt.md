# The heartbeat prompt

Create the heartbeat as a scheduled task (cloud sessions: `create_trigger`, firing into the coordinating session) or with `/loop` or a cron entry (local CLI: `<tod>/docs/playbook.md` §4, Running sessions), hourly on the schedule in `heartbeat.cron` (tod.config.json), with the prompt below, each `<tod>` replaced by your Tod folder (`tod` unless adopt.py ran with `--dir`) and nothing else changed.
The prompt is a harness path: log the old prompt in the harness change log (`hlog.py begin`) before changing it.

```
Heartbeat. Run `python3 <tod>/tools/harness/hlog.py heal`, then `python3 <tod>/tools/tod/lanes.py`. If it prints a line starting `== QUIET:` (not `== NOT QUIET:`) and nothing is ready to ship and no wake-up is scheduled: the quiet pause in `<tod>/docs/heartbeat.md`. Otherwise the lane check there.
```
