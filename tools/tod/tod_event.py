#!/usr/bin/env python3
"""tod_event.py: Tod's bookkeeping for a helper's done line, written once, in the formats the readers parse.

  tod_event.py done <Name> --session <id> --branch <branch> --hash <head> --cost <dollars|unknown>
               [--result "<what it did>"] [--ready <hash>] [--fable] [--tripwire "<range> · [<what> · ]<result>"]
               [--commit] [--root DIR]

It changes, and prints each change:
  - the handoff archive: one helper line appended to its last section, in the form
    "- <Name> (\\$<cost>[, Fable]): `<branch>` [ready `<h>`, done ]`<hash>`: <result>" ("cost not given" for unknown).
    The cost is the one the coordinator read from the session (the report carries none).
  - the tripwire log, with --tripwire: one row "- <YYYY-MM-DDTHH:MMZ> · <range> (<branch>) · <what> · <result>"
    (newest last; lanes.py reads the time and the range). <what> defaults to Tod's run on the helper's commits after its own.
    <result> starts "NONE" or "<n> lead(s)[, <m> fixed]", the convention tally.py counts.
  - the handoff: the helper's row taken out of the lane table under "## Children" (the row's session must be
    --session), the table left with its header when it was the last row; only the time in "**Last updated:**"
    restamped. Nothing else in the handoff changes: its live sections are still Tod's to rewrite.
  - with --commit: a commit of exactly those paths, subject "<Name> done: <branch> <hash>, archived", ending with the
    project's commit_trailer when the config has one. The hooks run as for any commit. It never pushes.

Every time comes from the clock (UTC). A refusal writes nothing. Paths come from tod.config.json (handoff,
handoff_archive, tripwire_log), under the repository Tod is adopted in, or --root (tests)."""
import argparse
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'harness'))
import todconfig

CFG = todconfig.load()
HANDOFF = CFG['handoff']
ARCHIVE = CFG.rel('handoff_archive')
TRIPWIRE = CFG.rel('tripwire_log')
STAMP = re.compile(r'(\*\*Last updated:\*\* )(\d{4}-\d\d-\d\d \d\d:\d\d)( UTC)')
RESULT = re.compile(r'^(NONE\b|[1-9]\d* leads?(?:, \d+ fixed)?(?=$|[ ;:(.]))')  # tally.py reads the same form
NAME = re.compile('^' + CFG.helper_re() + '$')
SESSION = r'session_[0-9A-Za-z]{20,}'


class Refused(Exception):
    pass


def now():
    """The clock in UTC, once: (handoff form 'YYYY-MM-DD HH:MM', log form 'YYYY-MM-DDTHH:MMZ')."""
    out = time.strftime('%Y-%m-%d %H:%M', time.gmtime())
    return out, out.replace(' ', 'T') + 'Z'


def dollars(s):
    return re.sub(r'(?<!\\)\$', r'\\$', s)


def cost_text(cost, fable):
    if cost == 'unknown':
        c = 'cost not given'
    else:
        m = re.fullmatch(r'\$?(\d+(?:\.\d{1,2})?)', cost)
        if not m:
            raise Refused(f'--cost {cost!r}: dollars (e.g. 7.92) or unknown')
        c = f'\\${float(m.group(1)):.2f}'
    return c + (', Fable' if fable else '')


def lane_edit(text, name, session, archive_label):
    """The handoff without the helper's lane row; the row removed and what the table became."""
    sec = re.search(r'^## Children\n', text, re.M)
    if not sec:
        raise Refused(f'{HANDOFF}: no "## Children" section')
    end = re.search(r'^## ', text[sec.end():], re.M)
    body_end = sec.end() + end.start() if end else len(text)
    lines = text[sec.end():body_end].split('\n')
    tab = [i for i, l in enumerate(lines) if l.startswith('|')]
    if not tab:
        raise Refused(f'{HANDOFF}: no lane table under "## Children" (no row for {name})')
    first = tab[0]
    last = first
    while last + 1 < len(lines) and lines[last + 1].startswith('|'):
        last += 1
    cell = lambda l, k: (l.strip().strip('|').split('|') + [''] * 3)[k].strip().strip('*').strip()
    rows = [i for i in range(first + 2, last + 1) if cell(lines[i], 1) == name]
    if len(rows) != 1:
        raise Refused(f'{HANDOFF}: {len(rows)} lane rows for {name} (want 1)')
    row = lines[rows[0]]
    sessions = re.findall(SESSION, row)
    if sessions and session not in sessions:
        raise Refused(f'{HANDOFF}: {name}\'s lane row names {sessions[0]}, not {session}')
    left = [i for i in range(first + 2, last + 1) if i != rows[0]]
    if left:
        new = lines[:rows[0]] + lines[rows[0] + 1:]
        became = f'{len(left)} row(s) left'
    else:
        new = lines[:rows[0]] + lines[rows[0] + 1:]   # the header stays: lanes.py reads an empty table as no helper
        became = 'the table is empty'
    return text[:sec.end()] + '\n'.join(new) + text[body_end:], row, became


def done(a, root):
    if not NAME.match(a.name):
        raise Refused(f'{a.name!r}: a helper name ends in {CFG["helper_suffix"]}')
    if not re.fullmatch(SESSION, a.session):
        raise Refused(f'--session {a.session!r}: a session id (session_…)')
    if not re.fullmatch(r'[\w./-]+', a.branch):
        raise Refused(f'--branch {a.branch!r}')
    for h in [a.hash] + ([a.ready] if a.ready else []):
        if not re.fullmatch(r'[0-9a-f]{7,40}', h):
            raise Refused(f'{h!r}: a commit hash (7–40 hex digits)')
    p = lambda rel: os.path.join(root, rel)
    for rel in (HANDOFF, ARCHIVE) + ((TRIPWIRE,) if a.tripwire else ()):
        if not os.path.isfile(p(rel)):
            raise Refused(f'no {rel} under {root}')
    trailers = CFG.trailer()
    stamp, logtime = now()

    # the archive's last section, and its line
    arch = open(p(ARCHIVE), encoding='utf-8').read()
    heads = re.findall(r'^## (.*)$', arch, re.M)
    if not heads:
        raise Refused(f'{ARCHIVE}: no "## " section to append to (start one: "## <date>: helpers done")')
    date = re.search(r'\d{4}-\d\d-\d\d', heads[-1])
    label = date.group(0) if date else heads[-1]
    hashes = f'ready `{a.ready}`, done `{a.hash}`' if a.ready else f'`{a.hash}`'
    result = ' '.join((a.result or f'results in `{CFG["scratch"].rstrip("/")}/{a.name.lower()}-report.md` on its branch').split())
    line = f'- {a.name} ({cost_text(a.cost, a.fable)}): `{a.branch}` {hashes}: {dollars(result)}'

    # the tripwire row
    row = None
    if a.tripwire:
        parts = [x.strip() for x in a.tripwire.split(' · ')]
        if len(parts) not in (2, 3) or not re.fullmatch(r'[^\s·]+\.\.[^\s·]+', parts[0]):
            raise Refused('--tripwire: "<base>..<ref> · <result>" or "<base>..<ref> · <what> · <result>"')
        rng, res = parts[0], parts[-1]
        what = parts[1] if len(parts) == 3 else f'Tod\'s tripwire on {a.name}\'s commits after its own run'
        if not RESULT.match(res):
            raise Refused(f'--tripwire result {res!r}: start it "NONE" or "<n> lead(s)[, <m> fixed]" (tally.py counts that form)')
        row = f'- {logtime} · {rng} ({a.branch}) · {what} · {res}'

    # the handoff
    hand = open(p(HANDOFF), encoding='utf-8').read()
    st = STAMP.search(hand)
    if not st:
        raise Refused(f'{HANDOFF}: no "**Last updated:** YYYY-MM-DD HH:MM UTC" line')
    hand2, gone, became = lane_edit(hand, a.name, a.session, label)
    hand2 = STAMP.sub(lambda m: m.group(1) + stamp + m.group(3), hand2, count=1)

    # every check passed: write
    with open(p(ARCHIVE), 'a', encoding='utf-8') as f:
        f.write(('' if arch.endswith('\n') else '\n') + line + '\n')
    print(f'{ARCHIVE}: appended to "## {heads[-1][:60]}":\n  {line}')
    if row:
        log = open(p(TRIPWIRE), encoding='utf-8').read()
        with open(p(TRIPWIRE), 'a', encoding='utf-8') as f:
            f.write(('' if log.endswith('\n') or not log else '\n') + row + '\n')
        print(f'{TRIPWIRE}: appended:\n  {row}')
    with open(p(HANDOFF), 'w', encoding='utf-8') as f:
        f.write(hand2)
    print(f'{HANDOFF}: lane row removed ({became}):\n  {gone}')
    print(f'{HANDOFF}: "Last updated" {st.group(2)} UTC -> {stamp} UTC (the rest of the line as it was)')

    if a.commit:
        paths = [HANDOFF, ARCHIVE] + ([TRIPWIRE] if row else [])
        msg = f'{a.name} done: {a.branch} {a.hash}, archived\n' + (f'\n{trailers}\n' if trailers else '')
        cmd = ['git', '-C', root, 'commit', '-q', '-F', '-', '--only', '--', *paths]
        print('commit: ' + shlex.join(cmd) + '  (the message on stdin:)')
        print(''.join(f'  | {l}\n' for l in msg.splitlines()), end='')
        r = subprocess.run(cmd, input=msg, capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        if r.returncode:
            sys.stderr.write(r.stderr)
            print(f'commit failed (rc {r.returncode}); the files above are written, not committed', file=sys.stderr)
            return r.returncode
        head = subprocess.run(['git', '-C', root, 'rev-parse', '--short=8', 'HEAD'], capture_output=True, text=True).stdout.strip()
        print(f'committed {head} (not pushed)')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='event', required=True)
    d = sub.add_parser('done', help="a helper's done line: archive it, log its tripwire, take its lane row out")
    d.add_argument('name')
    d.add_argument('--session', required=True)
    d.add_argument('--branch', required=True)
    d.add_argument('--hash', required=True, help='the pushed head hash from its done line')
    d.add_argument('--cost', required=True, help='dollars, as the coordinator read them from the session, or unknown')
    d.add_argument('--result', help='what it did, for the archive line (default: its report on its branch)')
    d.add_argument('--ready', help='the hash from its ready line, when it differs from --hash')
    d.add_argument('--fable', action='store_true', help='the helper ran on Claude Fable 5.2')
    d.add_argument('--tripwire', help='Tod\'s run on its commits after its own: "<range> · [<what> · ]<result>"')
    d.add_argument('--commit', action='store_true', help='commit exactly the changed paths (never pushes)')
    d.add_argument('--root', help='the repository root (default: the repository Tod is adopted in)')
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root) if a.root else CFG.repo
    try:
        return done(a, root)
    except Refused as e:
        print(f'tod_event.py: refused: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
