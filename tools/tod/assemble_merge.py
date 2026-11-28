#!/usr/bin/env python3
"""One release-assembly merge per call, run inside the assembly worktree.

  python3 <tod>/tools/tod/assemble_merge.py <ref> -m "<full commit message>"

1. `git merge --no-ff --no-commit <ref>`.
2. Resolves only the conflicts a release assembly always meets:
   - a file with a resolver in tod.config.json's merge_resolvers ({path: command}; a build stamp's tool, for one): the
     command is run with the path appended, and rc 0 means resolved (never `--ours`: it drops the other side's changes);
   - the tripwire log and the harness change log: the union of both sides (append-only logs);
   - the switch registry (tier.registry): the working branch's copy, which holds every key; the tree's copy is never
     what a gate runs.
   Any other conflict: stops with the merge left in progress, lists it, exits 1. Resolve it by hand, then commit.
3. Logs the harness paths the merge brings (`hlog.py begin "<subject>" --from <ref>`), if any.
4. Commits with the message as given (the caller writes the trailers: when the config has a commit_trailer, a message
   with no `Co-Authored-By:` line is refused before the merge starts, 2026-11-23), and prints the new head.
5. Prints PARTIAL BRANCH for a side branch whose head is not in the release while an earlier commit of it, not yet
   on the ship branch, is (it came in through a branch built on it): merge that branch too, or say why its later
   commits stay out (2026-11-23: a release carried a branch's early commit through another branch, not its reviewed head).
   A branch built on the head of a branch this release merged (its merge base is a merge commit's other parent)
   isn't flagged.
   `assemble_merge.py --check-partial` runs only this check on the worktree's HEAD.
6. Prints REGISTRY MISSING for each switch key a report the release brings (`<scratch>/*-report.md` changed in
   ship...HEAD) gives registry text for (`KEY: { what:`, bare, indented, quoted or in backticks; a key the same report
   calls retired or removed is skipped) that the working branch's registry lacks: add the entry there before the
   gate, whose switches-off run needs it (2026-11-23: four keys nearly reached a gate without entries).
   `assemble_merge.py --check-registry` runs only this check. It reads the remote's refs as last
   fetched: `git fetch` first, or a stale ref hides a newer head.
7. Prints NO PACKAGES when the lockfile's installed marker is missing (the ship tool's tests would fail on a missing
   package), and CLAUDE.md DIFFERS when the tree's CLAUDE.md isn't the working branch's: each ship brings the working
   branch's CLAUDE.md to the ship branch, logged first, because a helper session loads the ship branch's (2026-11-19).

Never loops over several refs: a conflict in one must stop the run before the next (2026-11-16: a shell loop
merged the next branch on top of an unresolved conflict and logged a stray entry).
"""
import os, re, shlex, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'harness'))
import todconfig

CFG = todconfig.load(todconfig.find_repo(os.getcwd()), install=todconfig.load().install)   # the assembly worktree's config
UNION = {CFG.rel('tripwire_log'), CFG.rel('harness_log')}
REGISTRY = CFG['tier']['registry']
WORKING = os.environ.get('WORKING_BRANCH') or CFG['working_branch']
REMOTE = CFG['remote']
SHIP_REF = CFG.ref('ship_branch')
SIDE, GATE = CFG['side_branch_prefix'], CFG['gate_branch_prefix']
SCRATCH = CFG['scratch'].rstrip('/') + '/'
RESOLVERS = CFG['merge_resolvers'] or {}
HLOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'harness', 'hlog.py')


def git(*a, check=True):
    r = subprocess.run(['git', *a], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f'git {" ".join(a)} failed:\n{r.stdout}{r.stderr}')
    return r


def union(path):
    s = open(path, encoding='utf-8').read()
    def keep(m):
        a = m.group(1).splitlines(True)
        b = m.group(2).splitlines(True)
        return ''.join(a + [x for x in b if x not in a])
    s2 = re.sub(r'<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n', keep, s, flags=re.S)
    if '<<<<<<<' in s2 or '>>>>>>>' in s2:
        return False
    open(path, 'w', encoding='utf-8').write(s2)
    return True


def main():
    if sys.argv[1:] == ['--check-partial']:
        for line in partial_branches():
            print(line)
        return
    if sys.argv[1:] == ['--check-registry']:
        lines = registry_missing()
        for line in lines:
            print(line)
        sys.exit(1 if any(l.startswith('REGISTRY CHECK FAILED') for l in lines) else 0)
    args = sys.argv[1:]
    if len(args) != 3 or args[1] != '-m' or not args[2].strip():
        sys.exit(__doc__)
    ref, msg = args[0], args[2]
    if CFG['commit_trailer'] and not re.search(r'^Co-Authored-By: .+$', msg, re.M):  # 2026-11-23: a release's first two merges went in without them
        sys.exit('the message has no trailers: end it with the Co-Authored-By lines the project uses '
                 '(commit_trailer), then run again; nothing was merged')
    if os.path.exists(git('rev-parse', '--git-path', 'MERGE_HEAD').stdout.strip()):
        sys.exit('a merge is already in progress here: finish or abort it first')
    git('rev-parse', '--verify', '--quiet', ref + '^{commit}')
    r = git('merge', '--no-ff', '--no-commit', ref, check=False)
    conflicted = [l for l in git('diff', '--name-only', '--diff-filter=U').stdout.split('\n') if l]
    left = []
    for f in conflicted:
        if f in RESOLVERS:
            if subprocess.run(shlex.split(RESOLVERS[f]) + [f]).returncode == 0:
                git('add', f); print(f'resolved {f}: {RESOLVERS[f]}'); continue
        elif f in UNION:
            if union(f):
                git('add', f); print(f'resolved {f}: union of both sides'); continue
        elif REGISTRY and f == REGISTRY:
            body = git('show', f'{WORKING}:{f}').stdout
            open(f, 'w', encoding='utf-8').write(body)
            git('add', f); print(f'resolved {f}: {WORKING}\'s copy'); continue
        left.append(f)
    if r.returncode and not conflicted:
        sys.exit(f'merge failed:\n{r.stdout}{r.stderr}')
    if left:
        print('UNRESOLVED (the merge is left in progress; resolve, `git add`, run each merge_resolvers command again '
              '(a stamp above was taken before your resolution), then commit):')
        for f in left: print('  ' + f)
        sys.exit(1)
    subject = msg.strip().split('\n')[0]
    h = subprocess.run([sys.executable, HLOG, 'begin', subject, '--from', ref], capture_output=True, text=True,
                       env={**os.environ, 'TOD_REPO': CFG.repo})
    out = (h.stdout + h.stderr).strip()
    if h.returncode and 'no paths' not in out:
        sys.exit(f'hlog begin failed:\n{out}')
    if 'logged' in out:
        print(out.split('\n')[-1])
    c = subprocess.run(['git', 'commit', '-q', '-F', '-'], input=msg, text=True, capture_output=True)
    if c.returncode:
        sys.exit(f'commit refused (the merge is left in progress):\n{c.stdout}{c.stderr}')
    print(git('log', '--oneline', '-1').stdout.strip())
    # 2026-11-25: a merge clean in the files it conflicted on broke another branch's test through a switch that test
    # stubbed around; Tod ran only the touched suites and pushed the gate head; a triage agent found it.
    test = CFG['commands'].get('test') or 'the full tests'
    print(f'BEFORE THE GATE PUSH: after the last merge, `{test}` in this worktree (0 fail), not only the suites a merge touched')
    lf = CFG['lockfile'] or {}
    if lf.get('installed') and os.path.exists(lf.get('file', '')) and not os.path.exists(lf['installed']):
        print(f"NO PACKAGES in this worktree: run `{CFG['commands'].get('install') or 'the install command'}` here before the ship tool (playbook §2, Ship)")
    work = git('show', f'{REMOTE}/{WORKING}:{CFG["claude_md"]}', check=False)
    try:
        ours = open(CFG['claude_md'], encoding='utf-8').read()
    except OSError:
        ours = None
    for line in partial_branches() + registry_missing():
        print(line)
    if work.returncode == 0 and ours != work.stdout:  # a helper session loads the ship branch's CLAUDE.md (2026-11-19)
        c = CFG['claude_md']
        print(f'CLAUDE.md DIFFERS from {REMOTE}/{WORKING}\'s: before the release, `hlog.py begin "<why>" {c}`, '
              f'then `git show {REMOTE}/{WORKING}:{c} > {c}` and commit both (playbook §2, Ship)')


KEY_TEXT = re.compile(r"(?<![A-Za-z0-9_])['\"`]?([A-Z][A-Z0-9]{0,3})['\"`]?:\s*`?\{\s*what:")
HAVE = re.compile(r"^\s*['\"]?([A-Z][A-Z0-9]{0,3})['\"]?:\s*\{\s*what:", re.M)   # a registry entry, not a // example


def registry_missing(head='HEAD', master=None):
    """Switch keys with registry text in a report this release brings that the working branch's registry lacks: lines to print.
    A git failure is named (REGISTRY CHECK FAILED), never read as nothing missing (tripwire, 2026-11-23)."""
    if not REGISTRY:
        return []
    master = master or SHIP_REF
    d = git('diff', '--name-only', f'{master}...{head}', '--', SCRATCH, check=False)
    r = git('show', f'{REMOTE}/{WORKING}:{REGISTRY}', check=False)
    if d.returncode or r.returncode:
        return [f'REGISTRY CHECK FAILED: {(d.stderr or r.stderr).strip()}']
    have = set(HAVE.findall(r.stdout))
    out = []
    for f in [f for f in d.stdout.split() if f.endswith('-report.md')]:
        body = git('show', f'{head}:{f}', check=False)
        if body.returncode:
            out.append(f'REGISTRY CHECK FAILED: {f}: {body.stderr.strip()}'); continue
        for k in dict.fromkeys(KEY_TEXT.findall(body.stdout)):
            if k in have or re.search(rf'\b{k}\b[^.\n]{{0,80}}\b(?:retired|removed)\b|\b(?:retire|remove)[a-z]*\b[^.\n]{{0,60}}\b{k}\b', body.stdout, re.I):
                continue
            out.append(f'REGISTRY MISSING: {k} (registry text in {f}): add its entry to {REMOTE}/{WORKING}\'s {REGISTRY} '
                       'before the gate (its switches-off run and brief.py --on need it)')
    return out


def partial_branches(head='HEAD', master=None):
    """Side branches (gates aside) whose head isn't in `head` though a commit of theirs not on the ship branch is: lines to print."""
    master = master or SHIP_REF
    # every remote branch, filtered here: for-each-ref's own pattern matches whole path parts, so a prefix with no
    # trailing slash (`agent-`) would match nothing
    refs = [l.strip() for l in git('for-each-ref', '--format=%(refname:short) %(objectname)', f'refs/remotes/{REMOTE}/').stdout.splitlines()
            if l.strip().startswith(f'{REMOTE}/{SIDE}')]
    tips = {}
    for l in refs:
        name, sha = l.split()
        if not name.startswith(f'{REMOTE}/{GATE}'):
            tips[name] = sha
    merged = set()                                     # heads the release merged by name: each merge commit's other parents
    for l in git('rev-list', '--merges', '--parents', f'{master}..{head}', check=False).stdout.splitlines():
        merged.update(l.split()[2:])
    out = []
    for name, sha in sorted(tips.items()):
        if git('merge-base', '--is-ancestor', sha, head, check=False).returncode == 0:
            continue                                   # its head is in: fine
        mb = git('merge-base', head, sha, check=False).stdout.strip()
        if not mb or git('merge-base', '--is-ancestor', mb, master, check=False).returncode == 0:
            continue                                   # nothing of it beyond master is in
        if mb in merged:
            continue                                   # built on the head of a branch this release merged: a later branch, not a
                                                       # partial one (a stray ref at the same commit doesn't count; tripwire, 2026-11-23)
        out.append(f'PARTIAL BRANCH: {name[len(REMOTE) + 1:]}: its {mb[:8]} is in this release but not its head {sha[:8]}: '
                   f'merge it too, or say why its later commits stay out (assemble_merge.py, 2026-11-23)')
    return out

if __name__ == '__main__':
    main()
