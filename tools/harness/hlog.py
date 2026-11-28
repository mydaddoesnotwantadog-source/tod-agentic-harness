#!/usr/bin/env python3
"""Tod's harness change log (owner's rule, 2026-11-07): every change to the harness is written down BEFORE it is made,
so a bad one can be undone; a small core changes only while the owner is watching; the heartbeat heals.

    hlog.py begin "why" PATH... [--owner "the owner's words"]   log a change before making it (stages the log)
    hlog.py begin "why" --from REF                              ... a merge: after git merge --no-commit REF,
                                                                the harness paths REF brings (then commit)
    hlog.py list [N]                                            the last N entries, readable
    hlog.py check-staged                                        the pre-commit hook: refuse an unlogged change
    hlog.py undo ID ["why"]                                     restore one entry's paths to before it; commit
    hlog.py heal                                                the heartbeat: self-test; if broken by a harness
                                                                change since the last good state, undo changes
                                                                newest first until it passes; commit and push

The harness paths (core and logged) and the log's place come from tod.config.json (todconfig.py: `harness`,
`harness_log`; the defaults are Tod's own folder, CLAUDE.md and the config file). The log is one JSON object a line:
begin {id, t, why, paths, base, owner?}; good {t, head}; undo {id, t, why, paths}. Give it a union merge in
.gitattributes (`<log> merge=union`). heal never undoes a change to tools/harness/ (itself) and never touches
uncommitted work.
"""
import json, os, random, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import todconfig

CFG = todconfig.load()
ROOT = CFG.repo
LOG = CFG.rel('harness_log')
SELF = CFG.inst('tools/harness/')
HOOKS = CFG.inst('tools/hooks/')
WORKING = CFG['working_branch']


def TRAILER():  # the tools' own commits (heal, undo) end with the project's trailer, if the config gives one
    t = CFG.trailer()
    return ('\n\n' + t) if t else ''


def git(*a, root=ROOT, check=False, inp=None):
    p = subprocess.run(['git', '-C', root, *a], capture_output=True, encoding='utf-8', errors='replace', input=inp)
    if check and p.returncode:
        sys.exit(f'git {" ".join(a)}: {p.stderr.strip()}')
    return p.stdout.strip() if p.returncode == 0 else None


def paths(root=ROOT):
    return CFG.harness_paths()


def covers(prefix, f):
    return f == prefix or (prefix.endswith('/') and f.startswith(prefix))


def kind_of(f, P):
    if any(covers(p, f) for p in P['core']):
        return 'core'
    return 'logged' if any(covers(p, f) for p in P['logged']) else None


def entries(text):
    out = []
    for line in (text or '').splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return sorted(out, key=lambda e: (e.get('t', ''), str(e.get('id', ''))))


def read_log(root=ROOT):
    try:
        return entries(open(os.path.join(root, LOG), encoding='utf8').read())
    except OSError:
        return []


def append(e, root=ROOT):
    os.makedirs(os.path.dirname(os.path.join(root, LOG)), exist_ok=True)
    with open(os.path.join(root, LOG), 'a', encoding='utf8') as f:
        f.write(json.dumps(e) + '\n')
    if git('add', LOG, root=root) is None:
        print(f'note: {LOG} is not staged (git ignores it here, as in a clone of Tod itself): the entry is local')


EMPTY_TREE = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'   # the base of a change logged before the first commit: nothing existed


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def begin(args):
    owner = None
    if '--owner' in args:
        i = args.index('--owner'); owner = args[i + 1]; del args[i:i + 2]
    ref = None
    if '--from' in args:
        i = args.index('--from'); ref = args[i + 1]; del args[i:i + 2]
    if not args:
        sys.exit('usage: hlog.py begin "why" PATH... [--owner "words"] | --from REF')
    why, ps = args[0], args[1:]
    P = paths()
    named = []
    for p in ps:  # 2026-11-19: a stray option (2026-11-18: "--help" was logged as a path) or a non-harness path is refused; a folder named without its slash covers its files
        if p.startswith('-'):
            sys.exit(f'refused: {p} is an option, not a path (begin "why" PATH... [--owner "words"] | --from REF)')
        if os.path.isdir(os.path.join(ROOT, p)) and not p.endswith('/'):
            p += '/'
        if not (kind_of(p, P) or any(covers(p, c) or covers(c, p) for c in P['core'] + P['logged'])):
            sys.exit(f'refused: {p} is not a harness path (tod.config.json, harness; todconfig.py prints them); log only what the change touches')
        named.append(p)
    ps = named
    if ref:
        if not git('rev-parse', '-q', '--verify', 'MERGE_HEAD'):
            sys.exit(f'refused: --from logs a merge in progress; run git merge --no-commit {ref} first, then this')
        mb = git('merge-base', 'HEAD', ref, check=True)
        ps += [f for f in (git('diff', '--name-only', '-z', mb, ref) or '').split('\0') if f and kind_of(f, P)]
    if not ps:
        sys.exit('no paths: name what the change touches')
    core = [p for p in ps if kind_of(p, P) == 'core' or any(covers(p, c) or covers(c, p) for c in P['core'])]
    if core and not owner:
        sys.exit(f'refused: {", ".join(core)} is the core harness: it changes only while the owner is watching '
                 '(begin ... --owner "<their words>"). Put it on the handoff\'s "For the owner" list.')
    e = {'id': time.strftime('%m%d%H%M%S', time.gmtime()) + '%02x' % random.randrange(256), 't': now(), 'kind': 'begin',
         'why': why, 'paths': sorted(set(ps)), 'base': git('rev-parse', '-q', '--verify', 'HEAD') or EMPTY_TREE}
    if owner:
        e['owner'] = owner
    append(e)
    print(f"harness #{e['id']} logged ({len(e['paths'])} path(s)); make the change, commit it with the log")


def list_(args):
    n = int(args[0]) if args else 15
    for e in read_log()[-n:]:
        k = e.get('kind')
        if k == 'begin':
            print(f"{e['t'][:16]} #{e['id']} {'CORE ' if e.get('owner') else ''}{e['why'][:110]}\n    {', '.join(e['paths'])[:150]}")
        elif k == 'undo':
            print(f"{e['t'][:16]} UNDO #{e['id']}: {e.get('why', '')[:110]}")
        elif k == 'good':
            print(f"{e['t'][:16]} self-test ok at {e['head'][:7]}")


def compiles(f):
    """The staged copy of one harness file parses or compiles: None, or what's wrong."""
    ext = os.path.splitext(f)[1]
    tool = {'.py': [sys.executable, '-c', 'import ast,sys; ast.parse(open(sys.argv[1]).read())'], '.mjs': ['node', '--check'],
            '.js': ['node', '--check'], '.cjs': ['node', '--check'], '.sh': ['sh', '-n'],
            '.json': [sys.executable, '-c', 'import json,sys; json.load(open(sys.argv[1]))']}.get(ext)
    shell = ext == '.sh' or (not tool and f.startswith(HOOKS))  # the hooks have no extension; the self-test checks them too
    if shell:
        tool = ['sh', '-n']
    if not tool:
        return None
    blob = subprocess.run(['git', '-C', ROOT, 'show', f':{f}'], capture_output=True)
    if blob.returncode:
        return None  # deleted or not in the index
    if shell and b'bash' in blob.stdout.split(b'\n', 1)[0]:
        tool = ['bash', '-n']  # a bash script (its #! line says so) is parsed by bash, as the self-test does
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as t:
        t.write(blob.stdout)
    try:
        r = subprocess.run(tool + [t.name], capture_output=True, encoding='utf-8', errors='replace')  # an odd byte in an error line must not crash the check
        return None if r.returncode == 0 else f'{f}: ' + ((r.stderr or r.stdout).strip().splitlines() or ['does not parse'])[-1][:200]
    except OSError as e:
        return f'{f}: cannot run {tool[0]} to check it ({e.strerror})'
    finally:
        os.unlink(t.name)


def check_staged(_args):
    P = paths()
    staged = [f for f in (git('diff', '--cached', '--name-only', '-z') or '').split('\0') if f and kind_of(f, P)]  # -z: names unquoted (an accented name was quoted and skipped)
    if not staged:
        return 0
    broken = [m for m in (compiles(f) for f in staged) if m]
    if broken:
        print('Commit refused: a harness tool being committed is broken:\n  ' + '\n  '.join(broken), file=sys.stderr)
        return 1
    head_log = {json.dumps(e, sort_keys=True) for e in entries(git('show', f'HEAD:{LOG}'))}
    new = [e for e in entries(git('show', f':{LOG}')) if json.dumps(e, sort_keys=True) not in head_log and e.get('kind') in ('begin', 'undo')]
    mh = git('rev-parse', '-q', '--verify', 'MERGE_HEAD')
    mainline = mh and subprocess.run(['git', '-C', ROOT, 'merge-base', '--is-ancestor', mh, CFG.ref('working_branch')],
                                     capture_output=True).returncode == 0
    bad = []
    for f in staged:
        if mh:
            # A merge: a file as one side had it isn't a new change, if that side is Tod's main line (checked there);
            # a child's branch (or a resolution) brings changes made here: logged first (hlog.py begin --from REF).
            sb, hb, mb = git('rev-parse', f':{f}'), git('rev-parse', f'HEAD:{f}'), git('rev-parse', f'{mh}:{f}')
            if sb == hb or (mainline and sb == mb):
                continue
        cov = [e for e in new if any(covers(p, f) for p in e.get('paths', []))]
        if not cov:
            bad.append(f'{f}: no new entry in {LOG} (hlog.py begin "why" {f}, before the change)')
        elif kind_of(f, P) == 'core' and not any(e.get('owner') or e.get('kind') == 'undo' for e in cov):
            bad.append(f'{f}: core harness, and its entry has no --owner (only while the owner is watching)')
    if bad:
        print('Commit refused (the harness change log):\n  ' + '\n  '.join(bad), file=sys.stderr)
        return 1
    return 0


def restore(e, root):
    """Each of the entry's paths back to its content at the entry's base (gone if it didn't exist then)."""
    for p in e['paths']:
        if p == LOG or p.startswith(SELF):
            continue
        p = p.rstrip('/')
        # exactly as at base: a file added since goes too (heal and undo refuse uncommitted harness work first)
        git('rm', '-r', '-q', '-f', '--ignore-unmatch', '--', p, root=root)
        if git('cat-file', '-e', f"{e['base']}:{p}", root=root) is not None:
            git('checkout', e['base'], '--', p, root=root, check=True)


def selftest(root):
    p = subprocess.run([sys.executable, os.path.join(HERE, 'selftest.py'), '--root', root, '--json'],
                       capture_output=True, text=True, timeout=600)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {'ok': False, 'failures': {'selftest': [p.stdout[-300:] + p.stderr[-300:]]}}


def dirty_harness(P):
    return [l[3:].strip('"') for l in (git('status', '--porcelain') or '').splitlines() if kind_of(l[3:].strip('"'), P)]


def undo_commit(e, why):
    restore(e, ROOT)
    append({'id': e['id'], 't': now(), 'kind': 'undo', 'why': why, 'paths': e['paths']})
    ps = [p.rstrip('/') for p in e['paths'] if p != LOG and not p.startswith(SELF)]
    msg = (f"Harness undo #{e['id']}: {why[:120]}\n\nRestores {', '.join(e['paths'])[:300]} to {e['base'][:7]}, "
           f"before: {e['why'][:200]}{TRAILER()}")
    git('commit', '-q', '-m', msg, '--', LOG, *ps, check=True)


def undo(args):
    if not args:
        sys.exit('usage: hlog.py undo ID ["why"]')
    e = next((x for x in read_log() if x.get('kind') == 'begin' and x['id'] == args[0]), None)
    if not e:
        sys.exit(f'no entry #{args[0]}')
    if dirty_harness(paths()):
        sys.exit(f'uncommitted harness changes ({", ".join(dirty_harness(paths()))[:200]}): commit or restore them first')
    undo_commit(e, args[1] if len(args) > 1 else 'undone by hand')
    print(f"undone #{e['id']}")


def heal(_args):
    P = paths()
    dirty = dirty_harness(P)
    r = selftest(ROOT)
    log = read_log()
    last_good = max((i for i, e in enumerate(log) if e.get('kind') == 'good'), default=-1)
    undone = {e['id'] for e in log if e.get('kind') == 'undo'}
    since = [e for e in log[last_good + 1:] if e.get('kind') == 'begin' and e['id'] not in undone]
    if r['ok']:
        if since and not dirty:
            append({'t': now(), 'kind': 'good', 'head': git('rev-parse', 'HEAD')})
            git('commit', '-q', '-m', 'Harness self-test ok: the last good state moves to here' + TRAILER(), '--', LOG)
        print(f'heal: self-test ok; {len(since)} change(s) since the last good state' + (' (marked good)' if since and not dirty else ''))
        return 0
    fails = '; '.join(f"{k}: {v[0][:120]}" for k, v in r['failures'].items())
    print(f'heal: SELF-TEST FAILED: {fails}')
    if dirty:
        print(f'heal: uncommitted harness changes ({", ".join(dirty)[:200]}): not touched. Commit or restore them, then heal again.')
        return 1
    cand = [e for e in since if not any(p.startswith(SELF) for p in e['paths'])]
    if not cand:
        print('heal: no harness change since the last good state to undo: not the harness. Put it on the handoff for the owner.')
        return 1
    # Which change broke it? Try on a scratch copy first, touching nothing here: each change undone alone (newest
    # first), so a good change made after the bad one stays; else all of them back to the last good state.
    tmp = tempfile.mkdtemp(prefix='heal-')
    git('worktree', 'add', '-q', '--detach', tmp, 'HEAD', check=True)
    culprit, all_ok = None, False
    try:
        nm = os.path.join(ROOT, 'node_modules')
        if os.path.isdir(nm):
            os.symlink(nm, os.path.join(tmp, 'node_modules'))
        for e in reversed(cand):
            git('reset', '-q', '--hard', 'HEAD', root=tmp)
            restore(e, tmp)
            if selftest(tmp)['ok']:
                culprit = e
                break
        if not culprit and len(cand) > 1:
            git('reset', '-q', '--hard', 'HEAD', root=tmp)
            for e in reversed(cand):
                restore(e, tmp)
            all_ok = selftest(tmp)['ok']
    finally:
        git('worktree', 'remove', '--force', tmp)
    if culprit:
        undo_commit(culprit, f'self-test failed after it: {fails}')
        print(f"heal: undid #{culprit['id']} alone ({culprit['why'][:80]})")
    elif all_ok:
        for e in reversed(cand):
            undo_commit(e, f'self-test failed after it: {fails}')
            print(f"heal: undid #{e['id']} ({e['why'][:80]})")
            if selftest(ROOT)['ok']:
                break
    else:
        print('heal: undoing the harness changes since the last good state does not fix it: not the harness. Nothing undone.')
        return 1
    if not selftest(ROOT)['ok']:
        print('heal: still failing after the undo: put it on the handoff for the owner.')
        return 1
    push = subprocess.run(['git', '-C', ROOT, 'push', '-q', CFG['remote'], f'HEAD:{WORKING}'], capture_output=True, text=True)
    print('heal: self-test ok again; ' + ('pushed' if push.returncode == 0 else f'push failed: {push.stderr.strip()[:200]}'))
    return 0


def main():
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ('list', [])
    fn = {'begin': begin, 'list': list_, 'check-staged': check_staged, 'undo': undo, 'heal': heal}.get(cmd)
    if not fn:
        sys.exit(__doc__)
    sys.exit(fn(args) or 0)


if __name__ == '__main__':
    main()
