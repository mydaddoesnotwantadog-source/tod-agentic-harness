#!/usr/bin/env python3
"""Every on/off default that differs between two trees, for matching against a release plan.

  python3 tools/tod/switch_defaults.py <old ref> <new ref> [repo dir] [--plan key=true,key=false,...]

The switch files are tod.config.json's tier.switch_files (plus tier.config_file): where the app keeps its on/off defaults.
Reads `key: true|false` in the switch files (code, not comments) on each side of `git diff -U0` and prints each key whose
value changed, appeared or went. Run it right after a ship's assembly and match every line to the plan: a switch the plan
ships off must not read true here (2026-11-14: a merge brought a switch in on; the gate caught it, not the assembly).

With --plan (the release plan's switches, by key; `file:key` when the name is common, e.g. `config.js:timed`), it exits 1 unless the new tree matches: every planned key reads its
planned value everywhere it is set in the switch files, and every changed default is in the plan.
"""
import os, re, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'harness'))
import todconfig

FILES = []   # set in main() from the config of the repository being read
PAT = re.compile(r'\b([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(true|false)\b')

def values_in(repo, ref, key):
    """Every value `key: true|false` takes in the switch files at ref (code, not comments), as (file, value).
    A key `file:name` (e.g. `config.js:timed`) looks only in the switch file ending with that file name."""
    out = []
    suffix, _, key = key.rpartition(':')
    for f in FILES:
        if suffix and not f.endswith(suffix): continue
        r = subprocess.run(['git', '-C', repo, 'show', f'{ref}:{f}'], capture_output=True, text=True)
        if r.returncode: continue
        for line in r.stdout.splitlines():
            for k, v in PAT.findall(re.sub(r'//.*$', '', line)):
                if k == key: out.append((f, v))
    return out

def main():
    args = sys.argv[1:]
    plan = None
    if '--plan' in args:
        i = args.index('--plan')
        if i + 1 >= len(args):
            print(__doc__); sys.exit(2)
        plan = {}
        for item in args[i + 1].split(','):
            k, _, v = item.strip().partition('=')
            if v not in ('true', 'false', 'gone'):
                print(f'--plan: {item!r} is not key=true, key=false or key=gone (a switch removed)'); sys.exit(2)
            plan[k] = v
        del args[i:i + 2]
    if len(args) < 2:
        print(__doc__); sys.exit(2)
    old, new = args[0], args[1]
    repo = args[2] if len(args) > 2 else '.'
    cfg = todconfig.load(todconfig.find_repo(repo))
    todconfig.warn(cfg)
    FILES[:] = list(dict.fromkeys([f for f in [cfg['tier']['config_file']] + list(cfg['tier']['switch_files'] or []) if f]))
    if not FILES:
        print('SWITCH DEFAULTS: no switch files in tod.config.json (tier.config_file, tier.switch_files): nothing was read')
        sys.exit(2)
    d = subprocess.run(['git', '-C', repo, 'diff', '-U0', old, new, '--', *FILES], capture_output=True, text=True, check=True).stdout
    was, now, where = {}, {}, {}
    f = None
    for line in d.splitlines():
        if line.startswith('+++ b/'): f = line[6:]; continue
        if line.startswith(('---', '+++', '@@', 'diff ', 'index ')) or not line[:1] in '+-': continue
        code = re.sub(r'//.*$', '', line[1:])
        for k, v in PAT.findall(code):
            (now if line[0] == '+' else was)[k] = v
            where[k] = f
    keys = sorted(set(was) | set(now))
    changed = [k for k in keys if was.get(k) != now.get(k)]
    print(f'SWITCH DEFAULTS {old}..{new}: {len(changed)} changed')
    for k in changed:
        print(f'  {k}: {was.get(k, "(none)")} -> {now.get(k, "(gone)")}   {where.get(k)}')
    if plan is None:
        return
    bad = []
    for k, v in plan.items():
        got = values_in(repo, new, k)
        if v == 'gone':  # a switch removed (2026-11-16): it must be gone from every switch file
            bad += [f'{k}: planned gone, still reads {g}   {f}' for f, g in got]
            continue
        if not got:
            bad.append(f'{k}: planned {v}, not found in the switch files')
        for f, g in got:
            if g != v: bad.append(f'{k}: planned {v}, reads {g}   {f}')
    def planned(k):  # a changed key is in the plan by its name, or as file:name for the file it changed in
        return k in plan or any(p.rpartition(':')[2] == k and p.rpartition(':')[0] and (where.get(k) or '').endswith(p.rpartition(':')[0]) for p in plan)
    for k in changed:
        if not planned(k): bad.append(f'{k}: changed ({was.get(k, "(none)")} -> {now.get(k, "(gone)")}), not in the plan')
    if bad:
        print(f'PLAN MISMATCH: {len(bad)}')
        for b in bad: print('  ' + b)
        sys.exit(1)
    print(f'PLAN OK: {len(plan)} planned, {len(changed)} changed, all match')

if __name__ == '__main__':
    main()
