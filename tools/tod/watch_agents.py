#!/usr/bin/env python3
"""Watch a running workflow's agents (docs/playbook.md §4). Python 3 standard library only; Linux, macOS, Windows.

Run it under Monitor beside every workflow (each line it prints is a notification):
    python3 tools/tod/watch_agents.py <workflow transcript dir> [--idle 600] [--every 900] [--max-minutes 120] [--until-done]

The transcript dir is the one the Workflow tool prints: agent-<id>.jsonl (the transcript), agent-<id>.meta.json (its
"description"; the file's mtime is the agent's start) and journal.jsonl ("started" and "result" lines per agentId).
Lines it prints:
    <label>: active (last write 42s ago; 2 running)     every --every seconds, naming the newest running agent
    STALL? <label> [<id>]: transcript idle 655s ...     a running agent's .jsonl has not grown for --idle seconds
    OVERTIME <label> [<id>]: running 121 min ...        a running agent started more than --max-minutes ago: stop it
    done: every started agent has a result              with --until-done, then exit 0
An alert repeats every --every seconds while it holds. "busiest" (the top node/python/.sh process) needs /proc: Linux only.
It gives up after --max-hours (default 12). Stop it with TaskStop when the workflow ends, or pass --until-done.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

SELF = os.getpid()


def read_meta(meta):
    try:
        with open(meta, encoding='utf-8') as f:
            return json.load(f).get('description')
    except (OSError, ValueError):
        return None


def read_journal(d):
    """(started {agentId: label}, finished {agentId}) from journal.jsonl, or None when there is no journal."""
    j = d / 'journal.jsonl'
    try:
        text = j.read_text(encoding='utf-8')
    except OSError:
        return None
    started, finished = {}, set()
    for line in text.splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue  # a line being written
        if o.get('type') == 'started' and o.get('agentId'):
            started[o['agentId']] = o.get('label')
        elif o.get('type') == 'result' and o.get('agentId'):
            finished.add(o['agentId'])
    return started, finished


def agents(d):
    """Every agent in the dir: {id, label, start, last} (start = .meta.json mtime, last = .jsonl mtime)."""
    out = []
    for t in d.glob('agent-*.jsonl'):
        aid = t.name[len('agent-'):-len('.jsonl')]
        meta = t.with_name(f'agent-{aid}.meta.json')
        try:
            last = t.stat().st_mtime
            start = meta.stat().st_mtime if meta.exists() else last
        except OSError:
            continue
        out.append({'id': aid, 'label': read_meta(meta), 'start': start, 'last': last})
    return out


def busiest():
    """The busiest node / python / .sh process over a 1 s sample, from /proc (Linux). None elsewhere."""
    proc = Path('/proc')
    if not (proc / 'stat').exists():
        return None
    try:
        hz = os.sysconf('SC_CLK_TCK')
        with open('/proc/uptime') as f:
            uptime = float(f.read().split()[0])
    except (OSError, ValueError, AttributeError):
        return None

    def sample():
        s = {}
        for p in proc.iterdir():
            if not p.name.isdigit() or int(p.name) == SELF:
                continue
            try:
                args = (p / 'cmdline').read_bytes().replace(b'\0', b' ').decode('utf-8', 'replace').strip()
                st = (p / 'stat').read_text().rsplit(')', 1)[1].split()
            except (OSError, IndexError):
                continue
            base = os.path.basename(args.split(' ', 1)[0]) if args else ''
            if not (base.startswith('node') or base.startswith('python') or ('sh' in base and '.sh' in args)):
                continue
            if 'watch_agents' in args or 'watch-agents' in args:
                continue
            # fields after "(comm)": state is [0]; utime [11], stime [12], starttime [19] (proc(5) fields 14, 15, 22)
            s[int(p.name)] = (int(st[11]) + int(st[12]), int(st[19]), args)
        return s

    a = sample()
    time.sleep(1)
    b = sample()
    best = None
    for pid, (cpu, started, args) in b.items():
        if pid in a:
            pct = 100.0 * (cpu - a[pid][0]) / hz
            if best is None or pct > best[0]:
                best = (pct, pid, uptime + 1 - started / hz, args)
    if best is None:
        return 'none'
    pct, pid, up, args = best
    return f'pid {pid} {pct:.0f}% cpu, up {up:.0f}s: {args}'[:120]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('dir', help='workflow transcript dir (the Workflow tool prints it)')
    ap.add_argument('--idle', type=float, default=600, help='STALL? after this many seconds without a transcript write')
    ap.add_argument('--every', type=float, default=900, help='a status line (and a repeat of any alert) this often, s')
    ap.add_argument('--max-minutes', type=float, default=120, help='OVERTIME once an agent has run this long')
    ap.add_argument('--until-done', action='store_true',
                    help='exit when every started agent has a result and none wrote for two minutes')
    ap.add_argument('--quiet', type=float, default=120, help=argparse.SUPPRESS)
    ap.add_argument('--poll', type=float, default=60, help='seconds between checks')
    ap.add_argument('--max-hours', type=float, default=12, help='give up after this long')
    o = ap.parse_args(argv)
    d = Path(o.dir)
    if not d.is_dir():
        print(f'watch_agents: no such dir: {d}', file=sys.stderr)
        return 2
    t_end = time.time() + o.max_hours * 3600
    last_status = 0.0
    alerted = {}  # (kind, id) -> when last printed
    while time.time() < t_end:
        now = time.time()
        all_ = agents(d)
        j = read_journal(d)
        if j is None:  # no journal: watch the newest agent, as the shell version did
            running = sorted(all_, key=lambda a: a['last'])[-1:]
        else:
            started, finished = j
            running = [a for a in all_ if a['id'] in started and a['id'] not in finished]
            for a in running:
                a['label'] = a['label'] or started[a['id']]
            if o.until_done and started and not running and all(now - a['last'] >= o.quiet for a in all_):
                print(f'done: every started agent has a result ({len(started)}); none wrote for {o.quiet:.0f}s', flush=True)
                return 0
        lines, top = [], None
        for a in running:
            label = a['label'] or '?'
            idle, ran = now - a['last'], (now - a['start']) / 60
            for kind, hit, msg in (
                    ('STALL?', idle > o.idle, f'transcript idle {idle:.0f}s'),
                    ('OVERTIME', ran > o.max_minutes, f'running {ran:.0f} min > {o.max_minutes:g}; last write {idle:.0f}s ago')):
                key = (kind, a['id'])
                if not hit:
                    alerted.pop(key, None)
                elif now - alerted.get(key, -1e18) >= o.every:
                    if top is None:
                        top = busiest()
                    lines.append(f'{kind} {label} [{a["id"]}]: {msg}' + (f'; busiest: {top}' if top else ''))
                    alerted[key] = now
        for line in lines:
            print(line, flush=True)
        if running and not lines and now - last_status >= o.every:
            newest = max(running, key=lambda a: a['start'])
            print(f'{newest["label"] or "?"}: active (last write {now - newest["last"]:.0f}s ago; {len(running)} running)', flush=True)
            last_status = now
        elif not running and now - last_status >= o.every:
            print(f'no agent running ({len(all_)} so far)', flush=True)
            last_status = now
        elif lines:
            last_status = now
        time.sleep(max(0.0, min(o.poll, t_end - time.time())))
    print(f'watch_agents: {o.max_hours:g} h limit', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
