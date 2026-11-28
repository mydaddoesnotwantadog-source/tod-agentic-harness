#!/usr/bin/env bash
# run_all.sh <tree> <old-tree> [--quick]: the comparison pattern (docs/playbook.md §3), in miniature.
#
# What a real project's version does, and this one shows:
#   - takes the two trees as arguments (worktrees or frozen copies), never "the current folder": a gate freezes both;
#   - --quick for the middle rounds, the full sweeps once before the pre-ship review;
#   - a time limit per rig (RIG_TIMEOUT, seconds): a rig that hangs is stopped and named, and fails the run;
#   - one summary at the end and an exit code a wrapper can read: 0 = every difference explained by a switch;
#   - SWITCHES_OFF=<keys> for the off run: with every new switch off, the new tree equals the old exactly.
# Never run two heavy rigs at once on one machine, and run gates on a child machine, not the coordinator's.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
QUICK=; ARGS=()
while [ $# -gt 0 ]; do case $1 in --quick) QUICK=--quick ;; *) ARGS+=("$1") ;; esac; shift; done
[ ${#ARGS[@]} -ge 2 ] || { echo "usage: run_all.sh <tree> <old-tree> [--quick]" >&2; exit 2; }
NEW=$(cd "${ARGS[0]}" && pwd) || exit 2
OLD=$(cd "${ARGS[1]}" && pwd) || exit 2
RIG_TIMEOUT=${RIG_TIMEOUT:-600}
with_timeout() { if command -v timeout >/dev/null 2>&1; then timeout "$@"; elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$@"; else shift; "$@"; fi; }
echo "new $NEW"; echo "old $OLD"; [ -z "${SWITCHES_OFF:-}" ] || echo "off $SWITCHES_OFF"
T0=$(date +%s)
echo "== comparison $QUICK"
with_timeout "$RIG_TIMEOUT" node "$HERE/compare.mjs" "$NEW" "$OLD"; rc=$?
[ $rc -ne 124 ] || echo "TIMEOUT compare.mjs after $RIG_TIMEOUT s" >&2
# A real run_all.sh adds its other rigs here (probes, end-to-end rigs), each with its own log and exit code, and skips
# the slow ones under --quick.
echo "== total $(( $(date +%s) - T0 )) s"
echo "RC $rc"
exit $rc
