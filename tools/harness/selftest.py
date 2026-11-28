#!/usr/bin/env python3
"""Is Tod's harness working?

    python3 tools/harness/selftest.py [--root DIR] [--json]

Checks only that the tools run, never the state of the work (a stale handoff, a red test or a failed gate is
state; undoing harness changes can't fix it, and heal must never undo good changes for it):
  1. config: tod.config.json parses and every key is one Tod reads;
  2. syntax: every .js/.mjs/.cjs (node), .py (compile), .sh and hook (sh -n), .json under the harness paths;
     the workflow templates parse as workflow scripts;
  3. lanes.py runs to its end (rc 0, its closing section printed);
  4. the pre-commit hook is installed in this checkout (core.hooksPath, or called from the repository's own hook),
     passes a commit of an ordinary file, and refuses a harness change with no log entry;
  5. CLAUDE.md keeps its rule sections (claude_md_sections; in a clone of Tod itself, templates/CLAUDE.md);
  6. the harness tools' own tests pass (tests/test_*.py, tests/*.test.mjs), and the project's own harness check
     (commands.harness_tests: a deploy config's test, for one), when the config names it.
Exit 0 when all pass, 1 otherwise. Under a minute. Read-only: a temporary index, nothing written in the tree.
--root: another checkout of the same repository (heal's scratch worktree); Tod sits at the same place in it.
"""
import argparse, glob, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import todconfig


def run(cmd, root, timeout=120, env=None, inp=None, shell=False):
    try:
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout, env=env, input=inp, shell=shell)
        return p.returncode, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired:
        return 124, f'timed out after {timeout} s'
    except OSError as e:
        return 127, str(e)


def harness_files(root, paths):
    out = []
    for p in paths['core'] + paths['logged']:
        full = os.path.join(root, p)
        if p.endswith('/') or p == '':
            for d, dirs, files in os.walk(full):
                dirs[:] = [x for x in dirs if x not in ('node_modules', '__pycache__', '.git', 'out', 'state')]
                out += [os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/') for f in files]
        elif os.path.isfile(full):
            out.append(p)
    return sorted(set(out))


def syntax(root, files, cfg):
    bad = []
    wf, hooks = cfg.inst('workflows/'), cfg.inst('tools/hooks/')
    for f in files:
        full = os.path.join(root, f)
        if f.startswith(wf) and f.endswith('.js'):
            # A workflow script: top-level await and return, so parse it as an async function body.
            js = ("const s=require('fs').readFileSync(process.argv[1],'utf8').replace(/^export const meta/m,'const meta');"
                  "new (Object.getPrototypeOf(async function(){}).constructor)(s)")
            rc, out = run(['node', '-e', js, full], root, 30)
        elif f.endswith(('.js', '.mjs', '.cjs')):
            rc, out = run(['node', '--check', full], root, 30)
        elif f.endswith('.py'):
            try:
                compile(open(full, encoding='utf8').read(), full, 'exec')
                rc, out = 0, ''
            except (SyntaxError, ValueError, OSError) as e:
                rc, out = 1, str(e)
        elif f.endswith('.sh') or f.startswith(hooks):
            first = open(full, encoding='utf8', errors='replace').readline()
            rc, out = run(['bash' if 'bash' in first else 'sh', '-n', full], root, 30)
        elif f.endswith('.json'):
            try:
                json.load(open(full, encoding='utf8'))
                rc, out = 0, ''
            except (ValueError, OSError) as e:
                rc, out = 1, str(e)
        else:
            continue
        if rc:
            bad.append(f'{f}: {out.strip().splitlines()[-1] if out.strip() else rc}')
    return bad


def hook(root, cfg):
    """The hook, run on a temporary index: an ordinary file passes; a harness file with no new log entry is refused."""
    rel = cfg.inst('tools/hooks/pre-commit')
    hookf = os.path.join(root, rel)
    if not os.path.isfile(hookf):
        return [f'{rel} missing']
    logged = cfg.harness_paths()['logged']
    folder = next((p for p in logged if p.endswith('/')), None)
    probe = (folder + 'zz-selftest.md') if folder else (logged[0] if logged else None)
    if probe is None:
        return ['no logged harness path in the config: nothing for the hook to guard']
    bad = []
    # Does git run it here? core.hooksPath is per checkout: unset in every fresh clone and on every helper machine. Checked
    # only where Tod is adopted in a project (a clone of Tod itself has no handoff or change log to guard).
    if cfg.install:
        r, cur = run(['git', 'config', '--get', 'core.hooksPath'], root, 30)
        cur = cur.strip()
        called = False
        same = cur and os.path.realpath(os.path.join(root, cur)) == os.path.realpath(os.path.join(root, cfg.inst('tools/hooks')))
        if not same:   # a relative or an absolute path to Tod's hooks folder both count
            r, gd = run(['git', 'rev-parse', '--git-path', 'hooks'], root, 30)
            try:
                with open(os.path.join(root, cur or gd.strip(), 'pre-commit'), encoding='utf8', errors='replace') as f:
                    called = rel in f.read()
            except OSError:
                called = False
            if not called:
                bad.append(f'not installed in this checkout: git config core.hooksPath {cfg.inst("tools/hooks")} (or call {rel} from your own pre-commit hook)')
    with tempfile.TemporaryDirectory() as tmp:
        idx = os.path.join(tmp, 'index')
        env = dict(os.environ, GIT_INDEX_FILE=idx)
        env.pop('TOD_REPO', None)   # the hook finds the checkout it runs in
        run(['git', 'read-tree', 'HEAD'], root, 30, env)
        rc, blob = run(['git', 'hash-object', '-w', '--stdin'], root, 30, inp='selftest\n')
        blob = blob.strip()
        # 1. an ordinary file: must pass
        run(['git', 'update-index', '--add', '--cacheinfo', f'100644,{blob},zz-selftest-ordinary.txt'], root, 30, env)
        rc, out = run(['sh', hookf], root, 60, env)
        if rc != 0:
            bad.append(f'the hook refuses an ordinary commit (rc {rc}): {out.strip()[-200:]}')
        # 2. a harness file, no new log entry: must be refused
        run(['git', 'read-tree', 'HEAD'], root, 30, env)
        run(['git', 'update-index', '--add', '--cacheinfo', f'100644,{blob},{probe}'], root, 30, env)
        rc, out = run(['sh', hookf], root, 60, env)
        if rc == 0:
            bad.append(f'the hook lets an unlogged harness change through ({probe})')
    return bad


def claude_md(root, cfg):
    f = cfg['claude_md']
    if not os.path.isfile(os.path.join(root, f)):
        if cfg.install:
            return [f'{f} missing: start from {cfg.inst("templates/CLAUDE.md")}']
        f = 'templates/CLAUDE.md'   # a clone of Tod itself: the template is what an adopter gets
    try:
        md = open(os.path.join(root, f), encoding='utf8').read()
    except OSError as e:
        return [str(e)]
    return [f'{f}: missing section: {s}' for s in cfg['claude_md_sections'] if s not in md]


def own_tests(root, cfg):
    bad = []
    env = dict(os.environ, TOD_SELFTEST='1')
    env.pop('TOD_REPO', None)
    tdir = os.path.join(root, cfg.inst('tests'))
    if glob.glob(os.path.join(tdir, 'test_*.py')):
        rc, out = run([sys.executable, '-m', 'unittest', 'discover', '-s', tdir, '-p', 'test_*.py'], root, 240, env)
        if rc:
            bad.append(f'{cfg.inst("tests")}/test_*.py rc {rc}: {out.strip()[-300:]}')
    js = sorted(f for ext in ('js', 'mjs', 'cjs') for f in glob.glob(os.path.join(tdir, '*.test.' + ext)))
    if js:
        rc, out = run(['node', '--test'] + js, root, 240, env)
        if rc:
            bad.append(f'{cfg.inst("tests")}/*.test.* rc {rc}: {out.strip()[-300:]}')
    cmd = (cfg['commands'] or {}).get('harness_tests')
    if cmd:
        rc, out = run(cmd, root, 240, env, shell=True)
        if rc:
            bad.append(f'commands.harness_tests ({cmd}) rc {rc}: {out.strip()[-300:]}')
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=None)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    own = todconfig.load()
    cfg = todconfig.load(os.path.abspath(a.root), install=own.install) if a.root else own
    root = cfg.repo
    res = {'config': list(cfg.problems)}
    res['syntax'] = syntax(root, harness_files(root, cfg.harness_paths()), cfg)
    env = dict(os.environ, TOD_REPO=root)
    rc, out = run([sys.executable, os.path.join(root, cfg.inst('tools/tod/lanes.py'))], root, 120, env)
    res['lanes'] = [] if rc == 0 and '== before ending the turn' in out else [f'lanes.py rc {rc}: {out.strip()[-300:]}']
    res['hook'] = hook(root, cfg)
    res['CLAUDE.md'] = claude_md(root, cfg)
    res['harness tests'] = [] if os.environ.get('TOD_SELFTEST') else own_tests(root, cfg)   # a test that runs the self-test doesn't nest
    ok = not any(res.values())
    if a.json:
        print(json.dumps({'ok': ok, 'failures': {k: v for k, v in res.items() if v}}))
    else:
        for k, v in res.items():
            print(f"{'ok  ' if not v else 'FAIL'} {k}" + ''.join(f'\n       {x}' for x in v))
        print('selftest: ' + ('ok' if ok else 'FAILED'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
