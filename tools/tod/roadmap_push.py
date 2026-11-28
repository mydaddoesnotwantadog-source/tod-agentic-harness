#!/usr/bin/env python3
"""The roadmap: one JSON file (config `roadmap`, default <scratch>/roadmap.json) is the source of truth for every step to
completion; lanes.py reads it (todo steps against free lanes, a builder no step names, a step stuck in 'checking').
This tool is the only writer, and it also writes one JSON file per phase (under <scratch>/.roadmap-out/, not committed)
for a live progress page's data store, if the project publishes one.

  roadmap_push.py init                           an empty roadmap, when there is none
  roadmap_push.py                                every phase's file; prints "<id> <path>"
  roadmap_push.py <phase-id> ...                 those phases only
  roadmap_push.py set <step-id> <state> [who]    change one step (state: done, active, checking, todo, owner, later,
                                                 blocked; who: the helper building it), save, print that phase's file
  roadmap_push.py detail <step-id> "<text>"      replace one step's detail, save, print that phase's file
  roadmap_push.py add <after-step-id> <new-id> <state> "<name>" "<detail>" [who]
                                                 a new step right after another, in its phase
  roadmap_push.py now "<text>"                   the page's "now" line (text, state running, the clock's time);
                                                 lanes.py warns when it's older than the handoff
  roadmap_push.py stats                          steps by state
  roadmap_push.py resave                         rewrite the file in this tool's format (after a hand edit reflowed it)
  roadmap_push.py log <log.json as read> "<text>"
                                                 the page's log as just read from its store, with one line on top (time
                                                 from the clock), at most 20; prints the file to send back. Never send a
                                                 log inline: an update replaces the whole list (2026-11-13).

The shape: {"phases": [{"id", "order", "name", "summary", "steps": [{"id", "name", "detail", "state", "who"}]}]}.
No times or estimates go in it (the owner's rule, 2026-11-13: timelines bias the work to rush or to drag).
"""
import json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'harness'))
import todconfig

CFG = todconfig.load()
SRC = CFG.path('roadmap')
OUT = os.path.join(CFG.repo, CFG['scratch'], '.roadmap-out')
STATES = {'done', 'active', 'checking', 'todo', 'owner', 'later', 'blocked'}


def load():
    try:
        with open(SRC, encoding='utf8') as f:
            return json.load(f)
    except OSError:
        sys.exit(f'no roadmap at {os.path.relpath(SRC, CFG.repo)}: roadmap_push.py init')


def write_phase(p):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, '.gitignore'), 'w') as f:
        f.write('*\n')
    doc = {'id': p['id'], 'order': p['order'], 'name': p['name'], 'summary': p.get('summary', ''),
           'steps': [{k: s[k] for k in ('id', 'name', 'detail', 'state', 'who') if s.get(k)} for s in p['steps']]}
    path = os.path.join(OUT, p['id'] + '.json')
    with open(path, 'w', encoding='utf8') as f:
        json.dump(doc, f, ensure_ascii=False)
    print(p['id'], path)


def save(rm):
    """Always this indent: a hand-made json.dump with another reflows the whole file (2026-11-14)."""
    os.makedirs(os.path.dirname(SRC), exist_ok=True)
    with open(SRC, 'w', encoding='utf8') as f:
        json.dump(rm, f, ensure_ascii=False, indent=2)
        f.write('\n')


def find(rm, sid):
    for p in rm['phases']:
        for i, s in enumerate(p['steps']):
            if s['id'] == sid:
                return p, i, s
    sys.exit('no step ' + sid)


def main(a):
    if '-h' in a or '--help' in a:
        print(__doc__)
        return
    if a[:1] == ['init']:
        if os.path.exists(SRC):
            sys.exit(f'{os.path.relpath(SRC, CFG.repo)} exists')
        save({'phases': [{'id': 'p1', 'order': 1, 'name': 'First phase', 'summary': '', 'steps': [
            {'id': 'p1-1', 'name': 'First step', 'detail': 'What done looks like.', 'state': 'todo'}]}]})
        print('wrote', os.path.relpath(SRC, CFG.repo))
        return
    rm = load()
    if a[:1] == ['resave']:
        save(rm)
        print('resaved', os.path.relpath(SRC, CFG.repo))
        return
    if a[:1] == ['detail']:
        if len(a) < 3:
            sys.exit('usage: detail <step-id> "<text>"')
        p, _, s = find(rm, a[1])
        s['detail'] = ' '.join(a[2:])
        save(rm)
        write_phase(p)
        return
    if a[:1] == ['add']:
        if len(a) < 6 or a[3] not in STATES:
            sys.exit('usage: add <after-step-id> <new-id> <state> "<name>" "<detail>" [who]')
        if any(s['id'] == a[2] for q in rm['phases'] for s in q['steps']):
            sys.exit('step ' + a[2] + ' exists')
        p, i, _ = find(rm, a[1])
        new = {'id': a[2], 'name': a[4], 'detail': a[5], 'state': a[3]}
        if len(a) > 6:
            new['who'] = ' '.join(a[6:])
        p['steps'].insert(i + 1, new)
        save(rm)
        write_phase(p)
        return
    if a[:1] == ['stats']:
        n = {}
        for p in rm['phases']:
            for s in p['steps']:
                n[s['state']] = n.get(s['state'], 0) + 1
        print(json.dumps(n, sort_keys=True), 'total', sum(n.values()))
        return
    if a[:1] == ['log']:
        if len(a) < 3:
            sys.exit('usage: log <log.json as read> "<text>"')
        import datetime
        with open(a[1], encoding='utf8') as f:
            cur = json.load(f)
        items = cur.get('items') or []
        if not items:
            sys.exit('the read copy has no items: read the log again before writing it')
        # 2026-11-16: a copy read two writes earlier nearly dropped a line; the read must hold the last line this tool wrote
        last_path = os.path.join(OUT, 'last-log-top.json')
        try:
            with open(last_path, encoding='utf8') as f:
                last = json.load(f)
        except (OSError, ValueError):
            last = None
        if last and not any(i.get('t') == last.get('t') and i.get('text') == last.get('text') for i in items):
            sys.exit('STALE READ: the copy has no line ' + last['t'] + ' (the last this tool wrote): read the log again. '
                     'If that line never reached the page, delete ' + last_path)
        t = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:00Z')
        out = {'items': ([{'t': t, 'text': ' '.join(a[2:])}] + items)[:20]}
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, 'run-log.json')
        with open(path, 'w', encoding='utf8') as f:
            json.dump(out, f, ensure_ascii=False)
        with open(os.path.join(OUT, 'last-log-top.json'), 'w', encoding='utf8') as f:
            json.dump(out['items'][0], f, ensure_ascii=False)
        print(path, 'items', len(out['items']), 'version read', cur.get('version', '(see the read result)'))
        # 2026-11-14: the now line sat an hour stale while the log moved; every log line checks it
        try:
            age = datetime.datetime.now(datetime.timezone.utc).timestamp() - os.path.getmtime(os.path.join(OUT, 'run-now.json'))
        except OSError:
            age = None
        if age is None or age > 1800:
            print('NOW LINE STALE (' + ('never written by this tool' if age is None else str(int(age // 60)) + ' min') + '): write it too: roadmap_push.py now "<text>"')
        return
    if a[:1] == ['now']:
        if len(a) < 2:
            sys.exit('usage: now "<text>"')
        import datetime
        t = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:00Z')
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, 'run-now.json')
        with open(path, 'w', encoding='utf8') as f:
            json.dump({'now': ' '.join(a[1:]), 'state': 'running', 'updated': t}, f, ensure_ascii=False)
        print(path, 'updated', t)
        return
    if a[:1] == ['set']:
        if len(a) < 3 or a[2] not in STATES:
            sys.exit('usage: set <step-id> <state> [who]; states: ' + ', '.join(sorted(STATES)))
        for p in rm['phases']:
            for s in p['steps']:
                if s['id'] == a[1]:
                    s['state'] = a[2]
                    if len(a) > 3:
                        s['who'] = ' '.join(a[3:])
                    elif a[2] not in ('active', 'checking'):
                        s.pop('who', None)
                    save(rm)
                    write_phase(p)
                    return
        sys.exit('no step ' + a[1])
    want = set(a)
    for p in rm['phases']:
        if not want or p['id'] in want:
            write_phase(p)


if __name__ == '__main__':
    main(sys.argv[1:])
