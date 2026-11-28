#!/usr/bin/env python3
"""prompts_stale.py: flag every open second-vendor review prompt that has gone stale (the owner's rule, 2026-11-24: stale
prompts come off the list at every heartbeat).

A review prompt is a markdown file in the review-prompts folder (config `review_prompts`, default
<scratch>/review-prompts/), written for the owner to paste into the second vendor's model by hand: section 1 a table of
the branches it reviews (| `tod/x` | `abc1234` | ...), section 3 the code it carries, each fenced block under a heading
that names its file. The open ones are listed, one id (file name without .md) a line, in open.txt there, most useful
first. An open prompt is stale when:
  - CODE: a block of code it carries (section 3) is no longer in that file on the ship branch nor on any branch the prompt
    reviews (its section 1 table), so the reviewer would read code nobody runs;
  - BRANCH: a branch it reviews has moved past the head the prompt names;
  - AGE: it was built more than --days days ago (config red_team.prompt_days, default 3) and is still open: its switches,
    owner answers and later reviews may have moved on without touching its code (2026-11-24: ten prompts sat up to five
    days, settled by other reviews and shipped fixes, and two were pasted while Tod rewrote them).
Each line says what to do: take it off the list at once, then rewrite it against today's code or drop it (playbook §6).
Silent when the project keeps no review prompts (no folder).

Usage: prompts_stale.py [--days N] [--ref REF]   (exit 0 always; lanes.py prints its lines at every heartbeat)
TOD_REPO: a stand-in repository (tests)."""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'harness'))
import todconfig

CFG = todconfig.load()
REPO = CFG.repo
DIR = CFG.path('review_prompts')
OPEN = os.path.join(DIR, 'open.txt')
SIDE = re.escape(CFG['side_branch_prefix'])
# a line that stands for left-out lines: a bare "..." or "…" (a prompt builder's), alone or as a comment, or a comment that
# says lines were left out; not code that starts with one ("...base,", "// ...and up again": Tod's tripwire, 2026-11-24)
ELIDE = re.compile(r'^\s*(?:(?://|#|/\*|\*)\s*)?(?:\.\.\.|…)\s*(?:\*/)?\s*$'
                   r'|^\s*(?://|#|/\*|<!--)\s*[\[(]?[^\n]*\b(?:omitted|snip|left out|elided|lines? \d+\s*(?:-|–|to)\s*\d+)\b', re.I)
PATHISH = re.compile(r'`([\w.-]+(?:/[\w.-]+)+\.\w+|[\w-]+\.(?:js|cjs|mjs|css|html|json|py))`')


def git(*args):
    try:
        p = subprocess.run(['git', '-C', REPO, *args], capture_output=True, text=True, timeout=20)
        return p.stdout if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def open_ids():
    """The open prompts' ids, in list order. None: the folder is there but open.txt can't be read (said, never silent)."""
    try:
        src = open(OPEN, encoding='utf-8').read()
    except OSError:
        return None
    return [l.split()[0] for l in src.splitlines() if l.strip() and not l.lstrip().startswith('#')]


def norm(t):
    return '\n'.join(l.rstrip() for l in t.splitlines())


def blocks(text):
    """(paths, code) for each fenced block of code in section 3 under a heading that names files (a block is good if any of
    them holds it); a diff (its heading, or a block whose language or lines are a diff's) is skipped: its branch head is
    checked instead."""
    s = text.find('\n## 3.')
    e = text.find('\n## 4.', s + 1)
    if s < 0:
        return []
    sec = text[s:e if e > 0 else len(text)].splitlines()
    out, paths, indiff, i = [], [], False, 0
    while i < len(sec):
        line = sec[i]
        if line.startswith('#'):
            if line.startswith('### '):
                indiff = bool(re.search(r'git diff|^### 3\.\d+ `' + SIDE, line))  # a branch's diff, down to the next ###
            paths = [] if indiff else PATHISH.findall(line)
            i += 1
            continue
        f = re.match(r'^(`{3,})([\w-]*)\s*$', line)
        if f:
            j = i + 1
            while j < len(sec) and sec[j].rstrip() != f.group(1):
                j += 1
            code = sec[i + 1:j]
            body = [l for l in code if l.strip()]
            isdiff = f.group(2) == 'diff' or (body and sum(1 for l in body if l[:1] in '+-@ ' and not l.startswith('  ')) >= 0.8 * len(body)
                                               and any(l.startswith(('@@', '+', '-')) for l in body))
            if paths and not isdiff:
                out.append((tuple(paths), '\n'.join(code)))
            i = j + 1
            continue
        i += 1
    return out


NUM = re.compile(r'^(\d+):(?: |$)')  # an excerpt's line numbers ("2233: function x() {", "2234:" for a blank line)


def chunks(code):
    """The block split at its elision lines (and, in a numbered excerpt, where the numbers jump); each piece of 2 or more
    lines must appear whole in the file."""
    ls = code.splitlines()
    body = [l for l in ls if l.strip() and not ELIDE.match(l)]  # "..." lines between numbered lines don't count against it (2026-11-24)
    numbered = bool(body) and sum(1 for l in body if NUM.match(l)) >= 0.9 * len(body)
    cur, res, last = [], [], None
    for l in ls:
        m = NUM.match(l) if numbered else None
        if m:
            k = int(m.group(1))
            if last is not None and k != last + 1 and cur:
                res.append(cur)
                cur = []
            last, l = k, l[m.end():]
        if ELIDE.match(l):
            if cur:
                res.append(cur)
            cur = []
        else:
            cur.append(l)
    if cur:
        res.append(cur)
    # a piece of one line is checked when it says enough to be found by chance only where it belongs (Tod's tripwire)
    return [norm('\n'.join(c)).strip('\n') for c in res
            if sum(1 for x in c if x.strip()) >= 2 or sum(len(x.strip()) for x in c) >= 20]


def branches(text):
    """(branch, head) from section 1's table: | `tod/x` | `abc1234` | ..."""
    return re.findall(r'^\| `(' + SIDE + r'[\w./-]+)` \| `([0-9a-f]{7,40})` \|', text, re.M)


def check(days=None, ref=None, now=None):
    now = now or time.time()
    days = float(CFG['red_team'].get('prompt_days', 3)) if days is None else days
    ref = ref or CFG.ref('ship_branch')
    lines = []
    if not os.path.isdir(DIR):
        return []
    ids = open_ids()
    if ids is None:
        return [f'REVIEW PROMPT CHECK BLIND: no {os.path.relpath(OPEN, REPO)} (one open prompt id a line): check the open prompts by hand']
    if ids and not (git('rev-parse', '--verify', '--quiet', ref) or '').strip():
        return [f'REVIEW PROMPT CHECK BLIND: {ref} does not resolve (fetch it): check the open prompts by hand']
    for pid in ids:
        f = os.path.join(DIR, pid + '.md')
        num = pid
        try:
            text = open(f, encoding='utf-8').read()
        except OSError:
            lines.append(f'REVIEW PROMPT MISSING: {num} is in open.txt but {os.path.relpath(f, REPO)} is not there')
            continue
        why = []
        refs = [ref]
        for b, head in branches(text):
            cur = (git('rev-parse', f'{CFG["remote"]}/{b}') or '').strip()
            if cur:
                refs.append(f'{CFG["remote"]}/{b}')
                if not cur.startswith(head):
                    why.append(f'{b} moved {head[:8]} -> {cur[:8]}')
        cache, gone = {}, []
        for paths, code in blocks(text):
            texts = []
            for path in paths:
                if path not in cache:
                    cache[path] = [norm(t) for t in (git('show', f'{r}:{path}') for r in refs) if t is not None]
                texts += cache[path]
            if not texts:
                continue  # no such file on the ship branch or the branches (a record's name, a report): nothing to compare
            name = paths[0] if len(paths) == 1 else ' or '.join(paths)
            if any(not any(c in t for t in texts) for c in chunks(code)) and name not in gone:
                gone.append(name)
        if gone:
            why.append('code no longer on the ship branch or its branch: ' + ', '.join(gone))
        ct = (git('log', '-1', '--format=%ct', '--', os.path.relpath(f, REPO)) or '').strip()
        at = int(ct) if ct.isdigit() else os.path.getmtime(f)  # not committed yet: the file's own time (Tod's tripwire)
        if now - at > days * 86400:
            why.append(f'built {(now - at) / 86400:.1f} days ago: re-check its switches, owner answers and later reviews')
        if why:
            lines.append(f'REVIEW PROMPT STALE: {num}: ' + '; '.join(why))
    if lines:
        lines.append('-> take each out of open.txt now, then rewrite it against today\'s code or drop it (playbook §6); '
                     'never change one the owner has already pasted')
    return lines


if __name__ == '__main__':
    a = sys.argv[1:]
    if '-h' in a or '--help' in a:
        print(__doc__)
        sys.exit(0)
    todconfig.warn(CFG)
    days = float(a[a.index('--days') + 1]) if '--days' in a else None
    ref = a[a.index('--ref') + 1] if '--ref' in a else None
    for l in check(days, ref):
        print(l)
