#!/usr/bin/env python3
"""Adopt Tod in a repository: copy it in, write the starting files, install the hook. Overwrites nothing.

    python3 tools/adopt.py <repo> [--dir tod] [--no-hook]
    python3 tools/adopt.py <repo> --restamp      rewrite the handoff's Last updated and Production lines from the clock
                                                 and git (the hook refuses a stamp over 20 minutes old), and nothing else

  1. copies this folder to <repo>/<dir>/ (not .git, .github, caches or its own publishing notes, docs/github-settings.md);
  2. writes <repo>/tod.config.json from tod.config.example.json, when there is none, with the working and ship branches
     set to the repository's default branch;
  3. writes <repo>/CLAUDE.md (what binds every session) and <repo>/TOD.md (the coordinating session's own rules) from the
     templates, when there are none; a CLAUDE.md already there keeps all its text, and the rule sections it lacks
     (claude_md_sections) are appended from the template;
  4. writes the handoff from templates/HANDOFF.md (stamped with the clock; the Production line from the ship branch's
     head and version when it resolves), the standing gate brief, the tripwire log, the ledger and the owner-questions
     file, when there are none;
  5. adds union-merge lines for the two append-only logs to .gitattributes;
  6. `git config core.hooksPath <dir>/tools/hooks`, unless the repository already has hooks (a hooksPath, or active files
     in .git/hooks, which a new hooksPath would silently turn off): then it says how to call Tod's hook from yours;
  7. logs the adoption in the harness change log (hlog.py begin ... --owner), so the hook lets the adopting commit through.
Then prints the commit line (explicit paths, never `git add -A`) and what is left for a person.
"""
import argparse, json, os, re, shutil, subprocess, sys, time

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {'.git', '.github', '__pycache__', 'node_modules', '.scratch'}
OWN = {os.path.join('docs', 'github-settings.md')}   # this repository's own publishing notes: no part of an adoption


def git(repo, *a):
    r = subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def write_new(path, text, done, repo):
    rel = os.path.relpath(path, repo)
    if os.path.exists(path):
        done.append(f'kept   {rel} (already there)')
        return False
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    done.append(f'wrote  {rel}')
    return True


def default_branch(repo):
    """The remote's default branch, else the branch checked out, else main."""
    head = git(repo, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD')
    if head and '/' in head:
        return head.split('/', 1)[1]
    return git(repo, 'symbolic-ref', '--short', 'HEAD') or 'main'


def stamp(hand, cfg, repo):
    """The handoff with its Last updated line at the clock and, when the ship branch resolves, its Production line at
    that branch's head and version (as lanes.py checks them)."""
    hand = re.sub(r'(\*\*Last updated:\*\*) \d{4}-\d\d-\d\d \d\d:\d\d UTC', r'\1 ' + time.strftime('%Y-%m-%d %H:%M', time.gmtime()) + ' UTC', hand, count=1)
    head = git(repo, 'rev-parse', '--short', cfg.ref('ship_branch'))
    if head:
        v = cfg['version'] or {}
        version = None
        if v.get('file'):
            try:
                data = json.loads(git(repo, 'show', f'{cfg.ref("ship_branch")}:{v["file"]}') or '{}')
                version = data.get(v.get('key') or 'version') if isinstance(data, dict) else None
            except ValueError:
                version = None
        said = re.search(r'Production: v?([\w.+-]+)\*\*', hand)
        ver = str(version).lstrip('v') if version else (said.group(1) if said else '0.0.0')
        hand = re.sub(r'Production: [^*]+\*\* \([^\s`]+ `[0-9a-f]{7,40}`', f'Production: v{ver}** ({cfg["ship_branch"]} `{head}`', hand, count=1)
    return hand


def sections(text, heads):
    """Each `## ` section of `text` named in `heads`, up to the next `## ` heading, in the template's order."""
    parts = re.split(r'(?m)^(?=## )', text)
    return ''.join(p.rstrip('\n') + '\n\n' for p in parts if p.split('\n', 1)[0].strip() in heads).rstrip('\n') + '\n'


def active_hooks(repo):
    d = git(repo, 'rev-parse', '--git-path', 'hooks')
    d = os.path.join(repo, d) if d and not os.path.isabs(d) else d
    try:
        return sorted(n for n in os.listdir(d) if not n.endswith('.sample') and os.path.isfile(os.path.join(d, n)))
    except (OSError, TypeError):
        return []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('repo', help='the top level of the repository to adopt Tod in')
    ap.add_argument('--dir', default='tod', help='the folder Tod is copied to (default: tod)')
    ap.add_argument('--no-hook', action='store_true', help='do not set core.hooksPath')
    ap.add_argument('--restamp', action='store_true', help="only rewrite the handoff's Last updated and Production lines")
    a = ap.parse_args(argv)
    repo = os.path.realpath(a.repo)
    top = git(repo, 'rev-parse', '--show-toplevel')
    if top is None or os.path.realpath(top) != repo:
        sys.exit(f'{repo} is not the top level of a git repository')
    d = a.dir.strip('/')
    dest = os.path.join(repo, d)
    if os.path.realpath(dest) == os.path.realpath(HOME) and not a.restamp:
        sys.exit('that is this folder: give the repository to adopt Tod in')
    sys.path.insert(0, os.path.join(HOME, 'tools', 'harness'))
    import todconfig
    if a.restamp:
        cfg = todconfig.load(repo, install=d)
        try:
            with open(cfg.path('handoff'), encoding='utf-8') as f:
                hand = f.read()
        except OSError:
            sys.exit(f'no handoff at {cfg["handoff"]}')
        with open(cfg.path('handoff'), 'w', encoding='utf-8') as f:
            f.write(stamp(hand, cfg, repo))
        print(f'restamped {cfg["handoff"]} (Last updated; Production when {cfg.ref("ship_branch")} resolves)')
        return 0
    done, wrote = [], False
    if os.path.exists(dest):
        done.append(f'kept   {d}/ (already there; to take a newer Tod see {d}/AGENTS.md, Upgrading Tod)')
    else:
        shutil.copytree(HOME, dest, ignore=lambda _d, names: [n for n in names if n in SKIP or n.endswith('.pyc')
                                                         or os.path.relpath(os.path.join(_d, n), HOME) in OWN])
        done.append(f'copied Tod to {d}/')
        wrote = True
    read = lambda rel: open(os.path.join(HOME, rel), encoding='utf-8').read()
    if not os.path.exists(os.path.join(repo, 'tod.config.json')):
        conf = json.loads(read('tod.config.example.json'))
        conf['working_branch'] = conf['ship_branch'] = default_branch(repo)
        wrote |= write_new(os.path.join(repo, 'tod.config.json'), json.dumps(conf, indent=2) + '\n', done, repo)
        done.append(f'       working_branch and ship_branch: {conf["ship_branch"]} (this repository\'s default branch)')
    else:
        done.append('kept   tod.config.json (already there)')
    cfg = todconfig.load(repo, install=d)
    fill = lambda t: t.replace('<tod>', d)
    if not write_new(os.path.join(repo, cfg['claude_md']), fill(read('templates/CLAUDE.md')), done, repo):
        with open(os.path.join(repo, cfg['claude_md']), encoding='utf-8') as f:
            have = f.read()
        missing = [h for h in cfg['claude_md_sections'] if h not in have]
        if missing:
            tpl = fill(read('templates/CLAUDE.md'))
            found = [h for h in missing if re.search(r'(?m)^' + re.escape(h) + r'\s*$', tpl)]
            if found:
                with open(os.path.join(repo, cfg['claude_md']), 'a', encoding='utf-8') as f:
                    f.write(('' if have.endswith('\n') else '\n') + '\n' + sections(tpl, found))
                done.append(f'merged {cfg["claude_md"]}: appended {", ".join(found)} from {d}/templates/CLAUDE.md '
                            '(nothing of yours changed; fill their <PROJECT: ...> slots)')
                wrote = True
            rest = [h for h in missing if h not in found]
            if rest:   # a claude_md_sections entry the template has no section for
                done.append(f'       MERGE BY HAND: {cfg["claude_md"]} lacks {", ".join(rest)}, which {d}/templates/CLAUDE.md '
                            'does not hold: write those sections (selftest.py requires them)')
    else:
        wrote = True
    wrote |= write_new(os.path.join(repo, cfg['tod_md']), fill(read('templates/TOD.md')), done, repo)
    wrote |= write_new(cfg.path('handoff'), stamp(fill(read('templates/HANDOFF.md')), cfg, repo), done, repo)
    wrote |= write_new(os.path.join(repo, cfg.rel('gate_brief')), fill(read('templates/briefs/gate.md')), done, repo)
    wrote |= write_new(cfg.path('tripwire_log'), read('templates/tripwire-log.md'), done, repo)
    wrote |= write_new(cfg.path('ledger'), read('templates/ledger.md'), done, repo)
    wrote |= write_new(cfg.path('owner_questions'), read('templates/owner-questions.md'), done, repo)
    ga = os.path.join(repo, '.gitattributes')
    have = open(ga, encoding='utf-8').read() if os.path.exists(ga) else ''
    lines = [f'{cfg.rel(k)} merge=union' for k in ('harness_log', 'tripwire_log') if f'{cfg.rel(k)} merge=union' not in have]
    if lines:
        with open(ga, 'a', encoding='utf-8') as f:
            f.write(('' if not have or have.endswith('\n') else '\n') + '\n'.join(lines) + '\n')
        done.append('added  union merges to .gitattributes')
        wrote = True
    hooks = f'{d}/tools/hooks'
    cur = git(repo, 'config', '--get', 'core.hooksPath')
    own = active_hooks(repo) if not cur else []
    call = f'call {hooks}/pre-commit from your own pre-commit hook (it exits non-zero to refuse a commit)'
    if a.no_hook:
        done.append('hook   not installed (--no-hook)')
    elif cur and cur.rstrip('/') == hooks:
        done.append(f'hook   core.hooksPath is already {hooks}')
    elif cur:
        done.append(f'hook   NOT installed: core.hooksPath is already {cur}; {call}')
    elif own:
        done.append(f'hook   NOT installed: {len(own)} hook(s) in .git/hooks ({", ".join(own[:4])}) would stop running; {call}')
    else:
        subprocess.run(['git', '-C', repo, 'config', 'core.hooksPath', hooks], check=True)
        done.append(f'hook   core.hooksPath = {hooks} (per checkout: run it again in each clone and worktree)')
    # The adoption is itself a harness change, core included: log it, so the hook lets its commit through.
    paths = [x for x in (d + '/', 'tod.config.json', cfg['claude_md'], cfg['tod_md']) if os.path.exists(os.path.join(repo, x.rstrip('/')))]
    if wrote:
        r = subprocess.run([sys.executable, os.path.join(dest, 'tools', 'harness', 'hlog.py'), 'begin', 'Adopt Tod', *paths,
                            '--owner', 'adopt.py, run by hand'], capture_output=True, text=True, env={**os.environ, 'TOD_REPO': repo})
        staged = 'not staged' not in r.stdout
        done.append((f'logged the adoption in the harness change log (staged {cfg.rel("harness_log")})' if staged else
                     'logged the adoption in the harness change log') if r.returncode == 0 else f'LOG FAILED: {(r.stdout + r.stderr).strip()[-200:]}')
    else:
        done.append('nothing new was written: no change-log entry')
    print('\n'.join(done))
    add = ' '.join(dict.fromkeys(paths + [cfg['scratch'].split('/')[0], '.gitattributes']))
    print(f'''
Next (the same order as {d}/AGENTS.md, steps 2 to 6):
  1. fill the project values: tod.config.json (app_files, commands: {d}/docs/config.md), then
     `python3 {d}/tools/harness/todconfig.py --check`; each <PROJECT: ...> slot in {cfg["claude_md"]} and {cfg["tod_md"]};
     {cfg["handoff"]} from the real state. Or ask Claude Code: claude "Read {d}/AGENTS.md and finish adopting Tod here"
  2. restamp, then commit with these paths only (the hook checks the handoff's stamp and the change log):
       python3 {d}/tools/adopt.py . --restamp
       git add {add} && git commit -m "Adopt Tod"
  3. python3 {d}/tools/harness/selftest.py && python3 {d}/tools/harness/hlog.py heal && python3 {d}/tools/tod/lanes.py
  Later harness changes: `python3 {d}/tools/harness/hlog.py begin "why" <paths>` before making each.''')
    return 0


if __name__ == '__main__':
    sys.exit(main())
