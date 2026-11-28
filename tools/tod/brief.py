#!/usr/bin/env python3
"""brief.py: a helper's brief skeleton with every fixed line written by the tool, not typed by Tod (2026-11-16).

The retro of 2026-11-16, cause B: 9 of a night's 20 retro lines came from Tod typing state by hand at speed: briefs
without the child's tripwire, the same switch key taken twice, a gate running the tree's own harness, a cost missing from
the done line. This tool writes those lines; Tod writes only "Why" and "The work" (and the reviewer's lens and the stop
rule, marked TOD: in the skeleton).

    brief.py <Name>Tod --kind builder|gate|measure|docs|harness [--path critical|server|ui] [--branch B] [--base REF]
             [--tier standard|fast --shape flip|removal] [--switch [N]] [--title T] [--box MIN] [--force] [--stdout]
    gate:    brief.py GateTod7 --kind gate --branch tod/gate-7 --old <shipped ref> [--on AA,BB] [--data [GLOBS]] [--critical]
             [--regate <first gate head>] [--part rigs|e2e --head <hash>]
    builder: --lens T writes the reviewer's lens; a lens that asks for each test to fail on the base drops the fixed sentence.
    brief.py <Name>Tod --start         the start prompt for the helper's session, once the brief is pushed
    brief.py --release KEY...          drop a reservation (a brief that was never sent)
    brief.py --free [N]                print the next N free switch keys, reserving nothing

Writes <scratch>/<name>-brief.md (refuses to overwrite without --force), and prints the start prompt for the new session.
--switch reserves free registry keys: not in the switch registry (tier.registry), not named in a running helper's brief
(the handoff's lane table), not already in <scratch>/switch-reservations.json; the reservation is written there, so the
next call can't take the same key (2026-11-16: the same key was taken twice).

Project wording comes from tod.config.json's `brief` (docs/config.md): the path names, the time boxes, the command a helper
must never run (the second vendor's CLI), the never-production line, and extra check lines per kind or path.
"""
import argparse
import datetime
import json
import os
import re
import string
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'harness'))
import todconfig

CFG = todconfig.load()               # TOD_REPO: a stand-in repository (tests)
REPO = CFG.repo
B = CFG['brief']
SCRATCH = CFG['scratch'].rstrip('/')
SUFFIX = CFG['helper_suffix']
NAME = CFG.helper_re()
WORKING, WORKING_REF = CFG['working_branch'], CFG.ref('working_branch')
TOD = lambda *p: os.path.join(REPO, SCRATCH, *p)
REGISTRY = lambda: os.path.join(REPO, CFG['tier']['registry']) if CFG['tier']['registry'] else None
RESERVED = lambda: TOD('switch-reservations.json')
HANDOFF = lambda: os.path.join(REPO, CFG['handoff'])
KINDS = ('builder', 'gate', 'measure', 'docs', 'harness')
BOX = {'builder': 90, 'gate': 60, 'measure': 60, 'docs': 45, 'harness': 60, **(B.get('time_box') or {})}
TRIPWIRE = CFG.inst('prompts/tripwire.md')
TIER_PY = CFG.inst('tools/tod/tier.py')
TEST = CFG['commands'].get('test') or 'the tests'
INSTALL = CFG['commands'].get('install') or ''
COMPARE = CFG['commands'].get('compare') or '<the comparison command>'
COMPARE_QUICK = CFG['commands'].get('compare_quick') or COMPARE
CLI = B.get('second_vendor_cli') or ''
NEVER_CLI = (f'Never run `{CLI}` (the second vendor\'s CLI). ' if CLI else '')
# A path on Tod's machine: its scratch folder or its own ~/.claude (transcripts, workflow scripts); a child can't read either.
# lanes.py flags the same pattern in a running child's brief.
TOD_LOCAL = re.compile(r'(?:/private)?/tmp/claude-[^\s`)\]\'",;]*|/root/\.claude/[^\s`)\]\'",;]*')


# The report's last line (CLAUDE.md, Helpers; tally.py reads it).
CHECKS_LINE = ('CHECKS tier=<t> triggers=<list> reviewer=B<n>/M<n>/m<n> fixed=<n> tripwire=<leads>/<fixed> mutants=<killed>/<run> '
               'brief=<brief commit> wall_min=<n>')
# A typed lens that already asks for each new or changed test to fail on the base (the fixed sentence is then left out).
LENS_TESTS = re.compile(r'\btests?\b[^.;]*\bfails? on\b', re.I)
PLACEHOLDER_PARENT = '<the coordinating session\'s id>'


def done_lines(name, branch, rep, box, checks, ready=False):
    """The report's CHECKS line (builders and harness), the ready line (builders), the brief diff before the done line, the
    done line (CLAUDE.md, Helpers: no cost, the coordinator reads it), the box."""
    f = f'{SCRATCH}/{name.lower()}-brief.md'
    out = []
    if checks:
        out.append(f'Its last line: `{CHECKS_LINE}` (`-` where a check wasn\'t owed). ')
    if ready:
        out.append(f'Send `@parent` `{name} ready: {branch} <hash>, tripwire run: <n> leads, <m> fixed` when your diff is complete. ')
    out.append(f'Before your done line, `git fetch {CFG["remote"]} {WORKING}` and `git diff <the brief commit your start prompt named> '
               f'{WORKING_REF} -- {f}`: do each step it adds, or name it `not done` in your report. Then send `{name} done: '
               f'{branch}, {rep} <head hash>, brief <brief commit>` (`git log -1 --format=%h {WORKING_REF} -- {f}`). '
               f'Time box: {box} minutes (a stop rule, not a target).')
    return ''.join(out)


def extra(kind):
    """The project's own check lines for a kind or path (brief.checks), each made a list item."""
    return ['- ' + l.lstrip('- ') for l in ((B.get('checks') or {}).get(kind) or [])]


def _tod_session():  # Tod's session id, one line in the session file (2026-11-18: Tod moved to a new session; a fixed id sent children's reports to the old one)
    return CFG.session()
DEFAULT_PARENT = _tod_session() or "<the coordinating session's id>"


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def read(p):
    try:
        return open(p, encoding='utf-8').read()
    except OSError:
        return ''


# ---- switch keys --------------------------------------------------------------------------------------------------------

def registry_keys(src=None):
    """Keys of the SWITCHES object: an indented `XX: {` (or quoted) line; commented examples (`//   R: {`) don't count."""
    src = (read(REGISTRY()) if REGISTRY() else '') if src is None else src
    return set(re.findall(r'''^[ \t]+['"]?([A-Z][A-Z0-9]{0,3})['"]?\s*:\s*\{''', src, re.M))


def lane_names(handoff=None):
    """Helper names in the handoff's lane table (the running briefs)."""
    s = read(HANDOFF()) if handoff is None else handoff
    table = re.search(r'\n(\| (?:Lane|Child) .*?)\n\n', s, re.S)
    if not table:
        return []
    rows = [r for r in table.group(1).split('\n') if r.startswith('|') and not r.startswith(('| Lane', '| Child', '|---'))]
    return sorted({m for r in rows for m in re.findall(r'\b(' + NAME + r')\b', r) if '**Done**' not in r})


def brief_keys(text):
    """Keys a brief names: 2–4-letter capitals on any line that says switch or key (conservative: a false hit only skips a key)."""
    keys = set()
    for line in text.splitlines():
        if re.search(r'switch|\bkeys?\b|registry', line, re.I):
            keys |= set(re.findall(r'\b([A-Z][A-Z0-9]{1,3})\b', line))
    return keys


def reservations():
    try:
        return json.load(open(RESERVED(), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def taken():
    t = registry_keys() | set(reservations())
    for n in lane_names():
        t |= brief_keys(read(TOD(n.lower() + '-brief.md')))
    return t


def free_keys(n, extra=()):
    """The next n free two-letter keys, A–Z order."""
    t = taken() | set(extra)
    out = []
    for a in string.ascii_uppercase:
        for b in string.ascii_uppercase:
            if a + b not in t:
                out.append(a + b)
                if len(out) == n:
                    return out
    raise SystemExit('brief.py: no free two-letter switch key')


def reserve(keys, name):
    r = reservations()
    for k in keys:
        if k in r or k in registry_keys():
            raise SystemExit(f'brief.py: switch key {k} is already taken ({r.get(k, "registry")})')
        r[k] = {'by': name, 't': now()}
    os.makedirs(os.path.dirname(RESERVED()), exist_ok=True)
    with open(RESERVED(), 'w', encoding='utf-8') as f:
        json.dump(r, f, indent=1, sort_keys=True)
        f.write('\n')


# ---- the brief ----------------------------------------------------------------------------------------------------------

def standing(name, parent, branch, base, kind, path, tier='standard', shape=None):
    # The owner's audit (2026-11-19): the generic rules live in CLAUDE.md's Helpers section; a brief repeats only the costly
    # ones (the second vendor's CLI, permission prompts, the branch and force pushes, the stand-in store). The start prompt
    # repeats the foreground wait and `date -u`.
    s = [f'You are {name}, a child of Tod (`{parent}`); CLAUDE.md\'s Helpers section holds your standing rules. {NEVER_CLI}'
         'Never run a command that asks for permission (a force, `rm -rf`, a delete outside '
         f'your scratch folder): report first. Push only to `{branch}` (from `{base}`); never a force push.']
    if kind == 'builder':
        if path != 'critical' and B.get('never_production'):
            s.append(B['never_production'])
        t = f'the fast path, {shape}' if tier == 'fast' else 'standard'
        s.append(f'Path: {(B.get("paths") or {}).get(path, path)}. Tier: {t} (CLAUDE.md, Verification tiers): run '
                 f'`python3 {TIER_PY} {base}` (the copy on `{WORKING_REF}`) on your diff before your checks, raise '
                 'the tier on each trigger it prints, never lower it, and paste its output, with your answer to each lead, into '
                 'your report.')
    elif kind == 'measure':
        s.append('Measure only: no app file changes, so no tripwire is owed.')
    elif kind == 'docs':
        s.append('Docs only: no app or harness file changes, so no tripwire is owed.')
    elif kind == 'harness':
        s.append('This is harness only: no app file changes; your own tripwire is still owed (Checks). The harness '
                 f'change log applies: before changing a harness path, `python3 {CFG.inst("tools/harness/hlog.py")} begin "why" <paths>`, and '
                 f'commit the log entry with the change; `{CFG.inst("tools/harness/")}` and `{CFG.inst("tools/hooks/")}` are the core and are not yours to change.')
    if (kind in ('builder', 'measure') and path == 'critical' or kind == 'measure') and CFG['tier']['rig']:
        s.append(f"Use the comparison harness on `{WORKING_REF}` ({', '.join('`' + r + '`' for r in CFG['tier']['rig'])}), never the tree's own copy.")
    return ' '.join(s)


def body(a, keys):
    name, kind = a.name, a.kind
    branch, base = a.branch, a.base
    title = a.title or 'TOD: the title'
    out = [f'# {name} brief: {title}' + {'harness': ' — harness only', 'docs': ' — docs only', 'measure': ' — measure only'}.get(kind, ''), '',
           standing(name, a.parent, branch, base, kind, a.path, a.tier, a.shape), '']
    if kind == 'builder':
        line = f'**Branch:** `{branch}`, from `{base}`. Compare against `{base}`.'
        if keys:
            ks = ', '.join(keys)
            line += (f' **Switch key{"s" if len(keys) > 1 else ""} {ks}** (reserved by `brief.py`, free in the registry and in '
                     f'every running brief), each {"ships **on**: with it off the tree equals the base exactly" if a.ships == "on" else "shipped **off**"}; registry text for each in your report.')
        out += [line, '']
    elif keys:
        out += [f'**Switch key{"s" if len(keys) > 1 else ""} {", ".join(keys)}** (reserved by `brief.py`).', '']
    out += ['## Why', '', 'TOD: why this work, with its sources (report, ledger row, commit).', '',
            '## The work', '', 'TOD: the numbered steps.', '']
    if kind != 'docs':
        out += ['## Checks']
    # One imperative line per owed check; the rule behind each is in CLAUDE.md's Verification tiers (the audit of the
    # instruction load, 2026-11-28: fixed check text was 44-50 % of a brief).
    if kind == 'builder':
        out.append(f'- {((INSTALL + ", then ") if INSTALL else "")}`{TEST}`: 0 fail.')
        out.append('- Switch: run the e2e files of the modules you change with each new or touched switch on; with every new switch off the tree equals the base exactly.')
        out.append('- Reach: list each place your change reaches (callers up to their entry points, shared classes and constants) and what changes there, measured; ask your tripwire about each.')
        out += extra('builder')
        if a.path == 'ui':
            vp = B.get('layout_viewports') or 'the project\'s smallest and most common viewports'
            out.append(f'- Layout: the reviewer measures box sizes against `{base}` with its own probe at {vp}.')
            out.append('- What\'s drawn: when a colour, size, tap target, control or newly shown text changes, the reviewer also runs an accessibility pass.')
            out += extra('ui')
        if a.path == 'critical':
            out.append('- Inputs: name each input the feature reads and whether the shipped defaults produce it; measure from a bad first input too.')
            out += extra('critical')
            out.append(f'- Comparison: `{COMPARE_QUICK}` against `{base}`: every difference listed and explained by a switch.')
        if a.tier == 'fast':
            out.append(f'- Fast path ({a.shape}: TOD: ' + ('the switch, and its earlier review and e2e or comparison with it on' if a.shape == 'flip'
                       else 'the code, and why it is dead') + '): no reviewer; if your diff leaves that shape, run one.')
        else:
            lens = a.lens or 'TOD: the lens.'
            tests = '' if a.lens and LENS_TESTS.search(a.lens) else f' It checks that each new or changed test fails on `{base}`.'
            out.append(f'- Reviewer: one {"independent" if a.path == "critical" else "adversarial"} subagent, lens: {lens}{tests} '
                       'It re-measures each number for the owner with its own probe '
                       '(`checked by <reviewer>`, else `numbers unchecked`); its prompt carries your rules; commit both probes beside the report.')
        out.append(f'- Tripwire: your own (`{TRIPWIRE}`, BRANCH `{branch}`, BASE `{base}`); log its row in `{CFG.rel("tripwire_log")}`.')
        out.append('- Stop rule: TOD: past about N app lines, or a choice for the owner: write it up.')
    elif kind == 'measure':
        out.append('- Inputs: name each input the measurement reads and whether the shipped defaults produce it; say so beside a number measured with one they don\'t.')
        out += extra('measure')
        out.append('- Each number for the owner: commit your probe beside the report with its command; mark it `numbers unchecked`.')
        out.append('- Stop rule: TOD: the stop rule.')
    elif kind == 'harness':
        out.append(f'- `python3 {CFG.inst("tools/harness/selftest.py")}` passes; a test for each new behaviour that fails without it; one line in the doc the change belongs to.')
        out.append(f'- Tripwire: your own (`{TRIPWIRE}`, BRANCH `{branch}`, BASE `{base}`), asked above all for silence where the tool should speak; log its row in `{CFG.rel("tripwire_log")}`.')
        out.append('- Stop rule: TOD: the stop rule.')
    if kind != 'docs':
        out.append('')
    rep = f'{SCRATCH}/{name.lower()}-report.md'
    if kind == 'builder':
        out += ['## Report and done line',
                f'`{rep}`, as CLAUDE.md\'s Helpers section lists'
                + (f' (the switch{"es" if len(keys) > 1 else ""} with registry text)' if keys else '') + '. '
                + done_lines(name, branch, rep, a.box, True, ready=True)]
    else:
        out += ['## Report and done line',
                f'`{rep}`: TOD: what it holds; the rest as CLAUDE.md\'s Helpers section lists. '
                + done_lines(name, branch, rep, a.box, kind == 'harness')]
    return '\n'.join(out) + '\n'


def regate_delta(first, branch):
    """The files a re-gate's delta changes (first gate head to the gate branch's head), from git; None when git can't read it."""
    import subprocess
    for head in (f'{CFG["remote"]}/{branch}', branch):
        p = subprocess.run(['git', '-C', REPO, 'diff', '--name-only', first, head], capture_output=True, text=True)
        if not p.returncode:
            return [l for l in p.stdout.split('\n') if l]
    return None


def gate_body(a):
    name, branch, old = a.name, a.branch, a.old
    data = ' --data ' + (a.data if a.data != True else 'default') if a.data else ''
    cmd = COMPARE if a.critical else COMPARE_QUICK
    rigs, e2e = a.part != 'e2e', a.part != 'rigs'
    scope = ('the re-gate' if a.regate else 'the gate') + (f', {a.part} part' if a.part else '')
    f = f'{SCRATCH}/{name.lower()}-brief.md'
    out = [f'# {name} brief: {scope} for `{branch}` against `{old}`', '',
           f'You are {name}, a gate (Tod is `{a.parent}`, `@parent`). Read `{CFG.rel("gate_brief")}` on '
           f'`{WORKING_REF}` and follow it; this page fixes its inputs. {NEVER_CLI}You change '
           'nothing in the repository and push nothing. Report first; never run a command that asks for permission (a force, '
           '`rm -rf`): nobody can approve it, and it stops you before you report; leave cleanup to the container.', '',
           '## Inputs', '']
    if a.head:
        out.append(f'- **Gate branch:** `{branch}`; freeze `{a.head}` (its head when this was written) into `<scratch>/new`, even if '
                   'the branch has moved, and name it on your first line.')
    else:
        out.append(f'- **Gate branch:** `{branch}`; freeze its head into `<scratch>/new` and name that hash on your first line.')
    out += [f'- **Old (shipped):** `{old}`, frozen into `<scratch>/old`.',
            f"- **Harness: this checkout's** (on `{WORKING_REF}`), never the copy inside the gate tree."]
    if a.regate:
        out.append(f'- **Re-gate** (the gate brief\'s Re-gate section, not the gate\'s full scope): the first gate ran '
                   f'`{a.regate}`; the delta `{a.regate}..<head>` adds no builder branch and no switch. Check '
                   f'`git diff --name-only {a.regate} <head>` against the Re-gate list.')
    if a.part:
        other = 'e2e' if a.part == 'rigs' else 'rigs'
        out.append(f'- **Split gate, {a.part} part:** another machine runs the {other} part on the same head; the gate passes '
                   'only when both parts PASS on it.')
    if rigs:
        out.append(f'- **Unit tests:** `{TEST}` in your checkout of the head.')
        out.append(f'- **The comparison:** `{cmd}` with new `<scratch>/new`, old `<scratch>/old`{data}'
                   + ((' (the full rigs, in place of the quick comparison: Re-gate).' if a.regate else
                       ' (the full rigs: a critical-path release).') if a.critical else '.'))
        if a.data:
            out.append('- **Data changed** (content the code reads, not code): the CODE block is the verdict; the DATA block is '
                       'reported.')
        if a.on:
            out.append(f'- **Switches the release turns on:** {a.on}. Also run the quick comparison with `SWITCHES_OFF={a.on}`: '
                       'with them off the tree equals the old exactly (playbook §3); any difference is a finding.')
    if e2e:
        out.append('- **The e2e suite**' + (f' (`{CFG["commands"]["e2e"]}`)' if CFG['commands'].get('e2e') else '') + ' in full, one file at a time, as the gate brief says.')
    out += ['- TOD: anything extra.', '',
            '## Report',
            f'Before it, `git fetch {CFG["remote"]} {WORKING}` and `git diff <the brief commit your start prompt named> {WORKING_REF} '
            f'-- {f}`: do each step it adds, or name it `not done`. '
            f'A message to `@parent`: first line `{name} <hash>: PASS` or `{name} <hash>: FAIL (<n> findings)`, then '
            '`brief <brief commit>`' + (f' and `part {a.part}`' if a.part else '') + ', '
            + ('the unit result, the comparison summary, ' if rigs else '') + ('each e2e file\'s counts, ' if e2e else '')
            + 'and each finding with its repro command. Under 4,000 characters. '
            f'Time box: {a.box} minutes (a stop rule, not a target).']
    return '\n'.join(out) + '\n'


def brief_commit(f, ref=WORKING_REF):
    """The short hash of the last commit on ref that touched the brief, from git (2026-11-23: Tod typed a hash that wasn't one into
    a start prompt); None when the brief isn't on ref yet."""
    import subprocess
    p = subprocess.run(['git', '-C', REPO, 'log', '-1', '--format=%h', ref, '--', os.path.relpath(f, REPO)],
                       capture_output=True, text=True)
    if p.returncode:  # no repo, no such ref (never fetched): say so, not "not on the ref yet"
        raise RuntimeError(f'git log {ref} failed: {p.stderr.strip() or p.returncode}')
    return p.stdout.strip() or None


def brief_unready(f, ref=WORKING_REF):
    """Why the brief as pushed can't start a child yet, or None: a "TOD:" line left unfilled, or a path on Tod's machine
    (its scratch folder), which a child on its own machine can't read (2026-11-24: a brief named Tod's scratch
    probes; the lane check caught it only after the start)."""
    import subprocess
    p = subprocess.run(['git', '-C', REPO, 'show', f'{ref}:' + os.path.relpath(f, REPO).replace(os.sep, '/')], capture_output=True, text=True)
    if p.returncode:
        return f'git show {ref} failed: {p.stderr.strip() or p.returncode}'
    b = p.stdout
    todo = [l.strip()[:80] for l in b.split('\n') if re.search(r'\bTOD:', l)]
    if todo:
        return f'the brief on {ref} still has {len(todo)} unfilled "TOD:" line(s), e.g. {todo[0]!r}: fill them, push, then --start'
    local = TOD_LOCAL.findall(b)
    if local:
        return f'the brief on {ref} names a path on Tod\'s machine ({local[0][:80]}): a child can\'t read it; commit the file under {SCRATCH}/ and name its repo path'
    return None


def placeholder_text(f, ref):
    """The brief as pushed on `ref` ('' when git can't read it: --start's own checks report that)."""
    import subprocess
    p = subprocess.run(['git', '-C', REPO, 'show', f'{ref}:' + os.path.relpath(f, REPO).replace(os.sep, '/')], capture_output=True, text=True)
    return '' if p.returncode else p.stdout


def start_prompt(name, parent, f, commit=None):
    rel = os.path.relpath(f, REPO)
    at = commit or '<the commit that adds this brief: `brief.py ' + name + ' --start` prints this prompt with it, once the brief is pushed>'
    return (f'You are {name}. `git fetch {CFG["remote"]} {WORKING}` and read `{rel}` on `{WORKING_REF}` (commit {at} or later); follow it. CLAUDE.md\'s rules apply, its Helpers and Verification tiers sections '
            f'first (if your tree\'s copy lacks them, read `{WORKING_REF}:{CFG["claude_md"]}`). Never end a turn while a job you started is '
            'running; a job over 9 minutes: start it detached with a wrapper that writes `RC <code>` as its last line, and poll for `^RC `. Every time you write comes from `date -u` at that moment. '
            f'Tod is session {parent} (`@parent`).')


def parent_from_handoff():  # tod-session.txt first (the new session writes it before anything else), then the handoff's line
    if _tod_session():
        return _tod_session()
    m = re.search(r'\*\*Last updated:\*\*[^\n]*?by Tod \(`(session_[0-9A-Za-z]+)`\)', read(HANDOFF()))
    return m.group(1) if m else DEFAULT_PARENT


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('name', nargs='?')
    ap.add_argument('--kind', choices=KINDS)
    ap.add_argument('--path', choices=('critical', 'server', 'ui'), default='critical', help='builder: the process path (CLAUDE.md, How to work)')
    ap.add_argument('--branch')
    ap.add_argument('--base')
    ap.add_argument('--tier', choices=('standard', 'fast'), default='standard', help='builder: the verification tier (CLAUDE.md)')
    ap.add_argument('--shape', choices=('flip', 'removal'), help='builder, --tier fast: a reviewed switch flipped on, or dead code removed')
    ap.add_argument('--switch', nargs='?', type=int, const=1, default=0, help='reserve N free switch keys (default 1)')
    ap.add_argument('--ships', choices=['on', 'off'], default='off', help='builder: the new switches ship on or off')
    ap.add_argument('--title')
    ap.add_argument('--box', type=int, help='the time box in minutes (default: brief.time_box for the kind)')
    ap.add_argument('--parent', help='the coordinating session\'s id (default: the session file, else the handoff\'s Last updated line)')
    ap.add_argument('--old', help='gate: the shipped ref to compare against')
    ap.add_argument('--on', help='gate: the switches the release turns on, comma-separated (SWITCHES_OFF run)')
    ap.add_argument('--data', nargs='?', const=True, default=None, help='gate: data the code reads changed (globs)')
    ap.add_argument('--critical', action='store_true', help='gate: a critical-path release: the full rigs')
    ap.add_argument('--force', action='store_true', help='overwrite an existing brief; with --start, skip the unfilled-line check')
    ap.add_argument('--regate', metavar='FIRST_HEAD', help='gate: a re-gate after a fix to the head a first gate ran (the gate brief, Re-gate)')
    ap.add_argument('--part', choices=('rigs', 'e2e'), help='gate: one part of a gate split across two machines (with --head)')
    ap.add_argument('--head', help='gate: the head to freeze (a split gate\'s two parts name the same one)')
    ap.add_argument('--lens', help='builder, standard tier: the reviewer\'s lens, written in place of its TOD: line')
    ap.add_argument('--stdout', action='store_true', help='print the brief instead of writing it; reserves nothing')
    ap.add_argument('--release', nargs='+', metavar='KEY', help='drop switch-key reservations (a brief never sent)')
    ap.add_argument('--free', nargs='?', type=int, const=5, metavar='N', help='print the next N free switch keys (default 5), reserving nothing')
    ap.add_argument('--start', action='store_true', help='print the start prompt for the new session, with the brief\'s commit on the working branch (BRIEF_REF) from git')
    a = ap.parse_args(argv)
    # A refusal is one line: the reason, without argparse's usage block (a usage mistake above still prints it).
    ap.error = lambda msg: ap.exit(2, f'{ap.prog}: {msg}\n')
    if a.start:
        if not a.name or not re.fullmatch(NAME, a.name):
            ap.error(f'--start needs the helper\'s name, <Job>{SUFFIX}')
        f = TOD(a.name.lower() + '-brief.md')
        try:
            c = brief_commit(f, os.environ.get('BRIEF_REF') or WORKING_REF)
        except RuntimeError as e:
            ap.error(f'{e}: `git fetch {CFG["remote"]} {WORKING}` first')
        if not c:
            ap.error(f'{os.path.relpath(f, REPO)} is not on {WORKING_REF} yet: commit and push it, `git fetch`, then --start')
        bad = None if a.force else brief_unready(f, os.environ.get('BRIEF_REF') or WORKING_REF)
        if bad:
            ap.error(bad + ' (--force skips this check, for a brief that only mentions such a path)')
        if PLACEHOLDER_PARENT in placeholder_text(f, os.environ.get('BRIEF_REF') or WORKING_REF):
            ap.error(f'the brief on {WORKING_REF} still says {PLACEHOLDER_PARENT}: write it again with --parent <session id> '
                     '--force (or put the id in by hand), commit and push, then --start')
        parent = a.parent or parent_from_handoff()
        if parent == PLACEHOLDER_PARENT:
            ap.error(f'no coordinating session id: pass --parent <session id>, or write it as one line in {CFG.rel("session_file")}')
        print(start_prompt(a.name, parent, f, c))
        return 0
    if a.release:
        r = reservations()
        for k in a.release:
            print(f'released {k}' if r.pop(k, None) else f'{k} was not reserved')
        json.dump(r, open(RESERVED(), 'w', encoding='utf-8'), indent=1, sort_keys=True)
        return 0
    if a.free:
        print(' '.join(free_keys(a.free)))
        return 0
    if not a.name or not a.kind:
        ap.error('a name and --kind are needed')
    if not re.fullmatch(NAME, a.name):
        ap.error(f'{a.name}: a helper is named <Job>{SUFFIX}')
    if a.kind == 'gate':
        if not a.branch or not a.old:
            ap.error(f'a gate needs --branch {CFG["gate_branch_prefix"]}<n> and --old <shipped ref>')
        if a.switch:
            ap.error('a gate reserves no switch key')
        if a.on:  # 2026-11-19: a gate got --on with an app setting the harness has no switch for, so its off run couldn't run
            unknown = [k for k in a.on.split(',') if k and k not in registry_keys()]
            if unknown:
                ap.error(f'--on {",".join(unknown)}: not in the comparison harness\'s switch registry '
                         f'({CFG["tier"]["registry"] or "tier.registry is not set"}): name only harness switches the release turns on; '
                         'an app setting that was already on is no switch to turn off')
    if a.kind == 'gate':
        if a.part and not a.head:
            ap.error('--part needs --head <hash>: both parts of a split gate freeze the same head')
        if a.regate:  # the delta's folders decide what a re-gate owes beyond the quick comparison (brief.regate_full)
            delta = regate_delta(a.regate, a.head or a.branch)
            if delta is None:
                ap.error(f'--regate: git can\'t read {a.regate}..{a.head or a.branch}: `git fetch {CFG["remote"]} {a.branch}` first')
            full = B.get('regate_full') or []
            if not a.critical and any(todconfig.match(x, full) for x in delta):
                a.critical = True
                print('brief.py: the delta touches ' + ', '.join(full) + ': the full rigs added', file=sys.stderr)
    elif a.regate or a.part or a.head:
        ap.error('--regate, --part and --head are for a gate')
    if a.lens and (a.kind != 'builder' or a.tier == 'fast'):
        ap.error('--lens is the reviewer\'s, on a standard-tier builder')
    a.parent = a.parent or parent_from_handoff()
    a.box = a.box or BOX[a.kind]
    short = re.sub(re.escape(SUFFIX) + r'\d*$', '', a.name).lower()
    a.branch = a.branch or f'{CFG["side_branch_prefix"]}{short}'
    if a.tier == 'fast' and (a.kind != 'builder' or not a.shape):
        ap.error('--tier fast is for a builder, with --shape flip|removal (CLAUDE.md, Verification tiers)')
    if a.shape and a.tier != 'fast':
        ap.error('--shape goes with --tier fast')
    if a.kind == 'builder' and not a.base:
        ap.error('a builder needs --base <ref> (what it branches from and is compared against)')
    a.base = a.base or WORKING_REF
    f = TOD(a.name.lower() + '-brief.md')
    if os.path.exists(f) and not a.force and not a.stdout:
        ap.error(f'{os.path.relpath(f, REPO)} exists: --force to overwrite')
    if a.switch and not REGISTRY():
        ap.error('--switch needs the switch registry (tier.registry in tod.config.json; examples/switches.mjs is the pattern)')
    keys = free_keys(a.switch) if a.switch else []
    text = gate_body(a) if a.kind == 'gate' else body(a, keys)
    if a.stdout:
        sys.stdout.write(text)
        return 0
    if keys:
        reserve(keys, a.name)
    os.makedirs(os.path.dirname(f), exist_ok=True)   # a new project has no scratch folder yet
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(text)
    print(f'wrote {os.path.relpath(f, REPO)}' + (f'; reserved switch key(s) {", ".join(keys)} in '
                                                  f'{os.path.relpath(RESERVED(), REPO)}' if keys else ''))
    if a.parent == PLACEHOLDER_PARENT:
        print(f'NOTE: no coordinating session id (--parent, or one line in {CFG.rel("session_file")}): the brief says '
              f'{PLACEHOLDER_PARENT}; replace it before pushing, or --start refuses')
    print('fill every "TOD:" line, commit and push the brief (and the reservation file), then pass the start prompt that '
          f'`brief.py {a.name} --start` prints (with the brief\'s commit from git) to the new session; its shape:')
    print()
    print(start_prompt(a.name, a.parent, f))
    return 0


if __name__ == '__main__':
    sys.exit(main())
