#!/usr/bin/env python3
"""tally.py: how often each check runs and catches something real, from the records the checks leave. Read-only.

  tally.py [--since YYYY-MM-DD] [--root DIR]

Per check: runs, runs with a real catch (as the record marks one), the date of the last catch, and records it can't read
("unparsed"). It counts only records in a form it can read and says how many it couldn't, rather than guess from prose.
Use it to decide which check earns its cost: a check with many runs and no catch is a candidate to narrow.

  helper reviewer, helper tripwire   the CHECKS line of each <scratch>/*-report.md (CLAUDE.md, Helpers: the report's
                                     last line, `CHECKS tier=… reviewer=B<n>/M<n>/m<n> fixed=<n> tripwire=<leads>/<fixed> …`,
                                     `-` where not owed). Reviewer: a catch is a blocker or major, or a finding fixed.
                                     Tripwire: a catch is a lead fixed. A report with no CHECKS line: "unparsed <n>".
                                     Dated by the report's newest commit (its file time when git has none).
  Tod's post-run tripwire            rows of the tripwire log whose <what> says "after its own" (Tod's run on
  seam tripwire                      a helper's later commits), or "seam" or "ship diff". A row counts when its result
                                     starts "NONE" or "<n> lead(s)[, <m> fixed]" (tod_event.py writes that form); a catch
                                     is a lead fixed. A prose result ("2 minors, both follow-ups") is unparsed.
  pre-ship review, completeness      ledger rows whose question says "pre-ship" (the critic: the question
  critic                             or the result names a critic). The result is prose: a review's catch is a sentence
                                     naming a blocker, major, serious or must-fix finding not refuted, or a verdict that
                                     held the ship ("ship after fixes", "fix first", "ship only with", "Held");
                                     a clean run says ship / no findings / no blocker or major. The critic's catch: a
                                     sentence naming the critic with something it found ("Critic: no gaps": clean).
                                     A row it can read neither way: unparsed.
  gate                               the gate lines tod_event.py writes in the handoff archive
                                     ("- GateTod8 (…): … `<hash>`: PASS" or "FAIL (<n>)"), dated by their section's
                                     heading; a catch is a FAIL with a finding. A gate reports by message, so the archive
                                     is its only record.

Paths come from tod.config.json (scratch, tripwire_log, ledger, handoff_archive)."""
import argparse
import glob
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'harness'))
import todconfig

CFG = todconfig.load()
SUFFIX = re.escape(CFG['helper_suffix'])
CHECKS = ('helper reviewer', 'helper tripwire', "Tod's post-run tripwire", 'seam tripwire', 'pre-ship review',
          'completeness critic', 'gate')
LOG_RESULT = re.compile(r'^(?:(NONE)\b|([1-9]\d*) leads?(?:, (\d+) fixed)?(?=$|[ ;:(.]))')


class Tally:
    def __init__(self):
        self.t = {c: {'runs': 0, 'caught': 0, 'last': None, 'unparsed': 0} for c in CHECKS}

    def add(self, check, date, caught):
        r = self.t[check]
        r['runs'] += 1
        if caught:
            r['caught'] += 1
            r['last'] = max(r['last'] or '', date or '') or None

    def bad(self, check):
        self.t[check]['unparsed'] += 1


def report_dates(root):
    """Each report's newest commit date (YYYY-MM-DD), from one git log; {} when git can't read the tree."""
    try:
        out = subprocess.run(['git', '-C', root, 'log', '--format=@%cs', '--name-only', '--', CFG['scratch'].rstrip('/') + '/'],
                             capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    dates, d = {}, None
    for l in out.splitlines():
        if l.startswith('@'):
            d = l[1:]
        elif l.endswith('-report.md') and l not in dates:
            dates[l] = d
    return dates


def reports(root, since, t, notes):
    dates = report_dates(root)
    files = sorted(glob.glob(os.path.join(root, CFG['scratch'], '*-report.md')))
    seen = unparsed = 0
    for f in files:
        rel = os.path.relpath(f, root).replace(os.sep, '/')
        day = dates.get(rel) or time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(f)))
        if since and day < since:
            continue
        seen += 1
        lines = re.findall(r'^\W{0,3}CHECKS\s+(\w+=.*)$', open(f, encoding='utf-8', errors='replace').read(), re.M)
        if not lines:
            unparsed += 1
            continue
        kv = dict(re.findall(r'(\w+)=(\S+)', lines[-1].strip('`* ')))
        rv, fx = kv.get('reviewer', ''), kv.get('fixed', '')
        m = re.fullmatch(r'B(\d+)/M(\d+)/m(\d+)', rv)
        if rv in ('-', ''):
            if not rv:
                t.bad('helper reviewer')
        elif m and re.fullmatch(r'\d+|-', fx or '-'):
            fixed = int(fx) if fx.isdigit() else 0
            t.add('helper reviewer', day, int(m[1]) + int(m[2]) > 0 or fixed > 0)
        else:
            t.bad('helper reviewer')
        tw = kv.get('tripwire', '')
        m = re.fullmatch(r'(\d+)/(\d+)', tw)
        if tw == '-':
            pass
        elif m:
            t.add('helper tripwire', day, int(m[2]) > 0)
        else:
            t.bad('helper tripwire')
    notes.append(f'reports: {seen} read, {seen - unparsed} with a CHECKS line, unparsed {unparsed}')


def tripwire_log(root, since, t, notes):
    try:
        rows = [l for l in open(os.path.join(root, CFG.rel('tripwire_log')), encoding='utf-8')
                if l.startswith('- 20')]
    except OSError:
        notes.append('tripwire log: none')
        return
    other = 0
    for l in rows:
        day = l[2:12]
        if since and day < since:
            continue
        parts = l.rstrip('\n').split(' · ')
        what = ' · '.join(parts[2:-1]) if len(parts) >= 4 else ''
        if re.search(r'after its own', what, re.I):
            check = "Tod's post-run tripwire"
        elif re.search(r'\bseam\b|ship diff', what, re.I):
            check = 'seam tripwire'
        else:
            other += 1
            continue
        m = LOG_RESULT.match(parts[-1].strip()) if len(parts) >= 4 else None
        if not m:
            t.bad(check)
            continue
        t.add(check, day, bool(m[3]) and int(m[3]) > 0)
    notes.append(f'tripwire log: {other} rows of other runs (a helper\'s own, a tool, a fix) not counted')


SENT = re.compile(r'(?<=[.;])\s+|:\**\s+(?=[A-Z*])')
CATCH = re.compile(r'\b[1-9]\d* (?:blockers?|majors?|serious)\b|(?<!no )(?<!0 )\bmust-fix\b|\b(?:ship after|fix first|ship only)\b'
                   r'|^\W*held\.|\b(?!(?:no|or|and|any|a|\d+)\b)[\w\'-]+ major\b(?! finding)', re.I)
CLEAN = re.compile(r'\*\*ship\*\*|ship as (?:is|built)|\bno (?:findings|blocker|must-fix|serious)|\b0 (?:blocker|major)'
                   r'|\baccept, |no findings', re.I)
CRITIC = re.compile(r"\bcritic(?:'s)?\b", re.I)
CRITIC_CLEAN = re.compile(r'\bno gaps?\b|\bnone\b|\bfound no\b|\breturned no\b|\bnothing\b', re.I)


def ledger(root, since, t, notes):
    try:
        rows = [l for l in open(os.path.join(root, CFG.rel('ledger')), encoding='utf-8') if l.startswith('| 20')]
    except OSError:
        notes.append('ledger: none')
        return
    n = 0
    for l in rows:
        c = [x.strip() for x in l.rstrip('\n').strip().strip('|').split('|')]
        if len(c) < 3 or 'pre-ship' not in c[1].lower():
            continue
        day = c[0][:10]
        if since and day < since:
            continue
        n += 1
        res = (c[-2] + '. ' if len(c) >= 7 and c[-2] not in ('none', '—', '-', '') else '') + c[-1]  # a verdict in the Limit column
        sents = [s for s in SENT.split(res) if s.strip()]
        live = [s for s in sents if not re.search(r'(?<!not )refuted', s, re.I)]
        if any(CATCH.search(s) for s in live):
            t.add('pre-ship review', day, True)
        elif CLEAN.search(res):
            t.add('pre-ship review', day, False)
        else:
            t.bad('pre-ship review')
        said = [s for s in sents if CRITIC.search(s)]
        if said:
            t.add('completeness critic', day, any(not CRITIC_CLEAN.search(s) for s in said))
        elif CRITIC.search(c[1]):
            t.bad('completeness critic')
    notes.append(f'ledger: {n} pre-ship rows (prose: read by the rule in this file\'s docstring)')


GATE = re.compile(r'^- \**((?:Re)?[Gg]ate[A-Za-z]*' + SUFFIX + r'\w*)\** \([^)]*\): (?:(?:ready |done )?`[^`]+`[,:]? )*(PASS|FAIL)\b(?: \((\d+))?')


def gates(root, since, t, notes):
    try:
        text = open(os.path.join(root, CFG.rel('handoff_archive')), encoding='utf-8').read()
    except OSError:
        notes.append('archive: none')
        return
    day, n = None, 0
    for l in text.splitlines():
        if l.startswith('## '):
            d = re.search(r'\d{4}-\d\d-\d\d', l)
            day = d.group(0) if d else None
            continue
        if not re.match(r'^- \**(?:Re)?[Gg]ate[A-Za-z]*' + SUFFIX + r'\w*\b', l):
            continue
        if since and (day is None or day < since):
            continue
        n += 1
        m = GATE.match(l)
        if not m:
            t.bad('gate')
            continue
        t.add('gate', day, m[2] == 'FAIL' and int(m[3] or 1) > 0)
    notes.append(f'archive: {n} gate lines')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--since', help='only records from this day on (YYYY-MM-DD, UTC)')
    ap.add_argument('--root', help='the repository root (default: the repository Tod is adopted in)')
    a = ap.parse_args(argv)
    if a.since and not re.fullmatch(r'\d{4}-\d\d-\d\d', a.since):
        ap.error('--since YYYY-MM-DD')
    root = os.path.abspath(a.root) if a.root else CFG.repo
    todconfig.warn(CFG)
    t, notes = Tally(), []
    reports(root, a.since, t, notes)
    tripwire_log(root, a.since, t, notes)
    ledger(root, a.since, t, notes)
    gates(root, a.since, t, notes)
    print(f'== tally{" since " + a.since if a.since else ""}: runs, runs with a real catch, last catch')
    w = max(len(c) for c in CHECKS)
    print(f'  {"check":<{w}}  {"runs":>5}  {"caught":>6}  {"last catch":<10}  unparsed')
    for c in CHECKS:
        r = t.t[c]
        print(f'  {c:<{w}}  {r["runs"]:>5}  {r["caught"]:>6}  {r["last"] or "-":<10}  {r["unparsed"]}')
    for n in notes:
        print('  ' + n)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
