#!/usr/bin/env python3
"""questions_check.py: every owner question that gives a number says who else measured it (2026-11-16).

The retro of 2026-11-16, cause A: a number reached a decision from only the helper that made it, six times in one night;
each time a second measurer changed it. So each entry in the owner-questions file (config `owner_questions`) that gives a
number carries `checked by <Name>` (a helper other than the one that built it) or `numbers unchecked`. lanes.py prints
OWNER QUESTION WITHOUT A CHECK for each one that carries neither, and SPLIT DOESN'T ADD UP where an entry writes a total
and its split in brackets that don't sum.

An entry: a `**<id>. ...` paragraph (1., 17., R1., J1., MH1.) or a `## <id>. ...` section, up to the next one or the next `## `.
Answered and withdrawn entries are skipped: the decision is made. A number: a digit outside the entry's id, a version (v1.2.3),
a date or time, a path, a URL, a switch or question name (R1, S3).

The sum check (best effort): "<N> <words> (<a> ..., <b> ..., <c> ...)": a whole number N (commas allowed), then within 100
characters, no sentence end and no other bare number, a bracket whose every comma- or semicolon-separated part starts with a
whole number (an "about" before it is allowed), each smaller than N. Ranges (805–917), decimals, percentages and a part without a leading number make
it skip that bracket: it can't tell a split from a list of examples, and says so in `--explain`.

    questions_check.py [FILE] [--explain]                 exit 1 when anything is flagged
    questions_check.py --status ID... [--digest FILE]     each question's state (answered, deferred, open) from the digest
                                                          (config `owner_digest`: "**Answered ...:**" paragraphs, open ones as "- **ID**")
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'harness'))
import todconfig

CFG = todconfig.load()
REPO = CFG.repo
DEFAULT = CFG.path('owner_questions')

ENTRY = re.compile(r'^(?:\*\*|## )([A-Z]{0,3}\d+)(?: \([a-z]+\))?\.\s', re.M)
CHECKED = re.compile(r'checked by [`*]*[A-Z][A-Za-z0-9]*' + re.escape(CFG['helper_suffix']) + r'\b|numbers unchecked', re.I)
DECIDED = re.compile(r'\*\*Answered\b|^\*\*[A-Z]{0,3}\d+\.[^\n]*\*\*\s*Withdrawn\b|\bWithdrawn \(', re.M)
NOISE = re.compile(
    r'https?://\S+'                       # URLs
    r'|`[^`]*`'                          # code, paths, hashes
    r'|\bv\d+(?:\.\d+)+\b'               # versions
    r'|\b\d{4}-\d\d-\d\d\b'              # dates
    r'|\b\d\d:\d[\dx]\b'                 # times, 05:1x
    r'|\b[A-Z]{1,3}\d+[a-z]?\b'          # question and switch names: R1, MH1, Q17, H2
    r'|\(\w+ \d{4}\)')                   # (version 15)-style tags are kept; this is a fallback
NUM = re.compile(r'(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?')


def entries(text):
    """[(id, body)] for each entry; a body ends at the next entry or the next `## ` heading."""
    out = []
    marks = list(ENTRY.finditer(text))
    heads = [m.start() for m in re.finditer(r'^## ', text, re.M)]
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        nxt = [h for h in heads if m.start() < h < end]
        if nxt:
            end = nxt[0]
        out.append((m.group(1), text[m.start():end]))
    return out


def numbers(body):
    """The numbers an entry gives, after the id and the noise are taken out."""
    s = ENTRY.sub('', body, count=1)
    s = re.sub(r'^## [^\n]*', '', s)          # a section's heading (its report names, version tags)
    s = re.sub(r'version \d+', '', s, flags=re.I)
    s = NOISE.sub(' ', s)
    return NUM.findall(s)


def splits(body):
    """[(total, parts, ok)] for each "<N> ... (<a> ..., <b> ...)" the parser can read."""
    s = NOISE.sub(lambda m: ' ' * len(m.group(0)) if not m.group(0).startswith('`') else ' ', body)
    out = []
    for m in re.finditer(r'(?<![\w.–-])(\d[\d,]*)(?![\d.,]*\d)(?![–-]\d)(?=\s)', s):
        total = int(m.group(1).replace(',', ''))
        rest = s[m.end():m.end() + 100]
        p = rest.find('(')
        if p < 0:
            continue
        lead = rest[:p]
        if re.search(r'[.;:!?](?:\s|$)', lead) or NUM.search(lead) or '%' in lead:
            continue
        inner = s[m.end() + p + 1:]
        depth, j = 1, 0
        while j < len(inner) and depth:
            depth += {'(': 1, ')': -1}.get(inner[j], 0)
            j += 1
        if depth:
            continue
        parts = [x.strip() for x in re.split(r'[,;]\s+', inner[:j - 1]) if x.strip()]
        if len(parts) < 2:
            continue
        vals = []
        for x in parts:
            mm = re.match(r'(?:about\s+)?(\d[\d,]*)(?![\d.,]*\d)(?![–-]\d)(?!\s*%)\b', x)
            if not mm:
                vals = None
                break
            vals.append(int(mm.group(1).replace(',', '')))
        if vals and max(vals) < total:  # a split's parts are each smaller than its total ("12 items (5 kinds, 7 minutes)" isn't one)
            out.append((total, vals, sum(vals) == total))
    return out


def check(text):
    """(flags, notes): flags are the lines lanes.py prints; notes say what was skipped and what was read."""
    flags, notes = [], []
    for qid, b in entries(text):
        first = b.strip().splitlines()[0][:80]
        if DECIDED.search(b):
            notes.append(f'{qid}: answered or withdrawn, skipped')
            continue
        nums = numbers(b)
        if nums and not CHECKED.search(b):
            flags.append(f'OWNER QUESTION WITHOUT A CHECK: {qid} ({len(nums)} numbers, e.g. {", ".join(nums[:3])}): '
                         f'add "checked by <Name>" (not its builder) or "numbers unchecked"  [{first}]')
        for total, parts, ok in splits(b):
            sp = ' + '.join(map(str, parts))
            if ok:
                notes.append(f'{qid}: split {total} = {sp} adds up')
            else:
                flags.append(f"SPLIT DOESN'T ADD UP: {qid}: {total} written, its split {sp} = {sum(parts)}")
    return flags, notes


DIGEST = CFG.path('owner_digest')


def status(ids, digest=None):
    """--status ID...: each owner question's state from the digest, newest answer first, before Tod calls one open in a message,
    a brief or a review prompt (2026-11-24: Tod told the owner a question was open, answered the day before)."""
    try:
        text = open(digest or DIGEST, encoding='utf-8').read()
    except OSError:
        return [f'{i}: no digest' for i in ids]
    paras = [p for p in re.split(r'\n\s*\n', text) if p.strip()]
    out = []
    for q in ids:
        hit = re.compile(r'(?<![\w-])' + re.escape(q) + r'(?![\w-])')
        said = []
        for p in paras:
            m = re.match(r'\*\*(Answered[^*]*?):?\*\*', p)
            if m:
                ans, _, dfr = p.partition('**Deferred:**')
                if hit.search(ans):
                    said.append(f'answered ({m.group(1).replace("Answered ", "")}): ' + ' '.join(ans[m.end():].split())[:160])
                if hit.search(dfr):
                    said.append('deferred: ' + ' '.join(dfr.split())[:160])
        if said:
            out.append(f'{q}: ' + ' | '.join(said))
        elif any(re.match(r'- \*\*' + re.escape(q) + r'\*\*', p.strip()) for p in text.split('\n')):
            out.append(f'{q}: open')
        else:
            out.append(f'{q}: not in the digest')
    return out


def main(argv):
    if '-h' in argv or '--help' in argv:
        print(__doc__)
        return 0
    if '--status' in argv:  # questions_check.py --status ID... [--digest FILE]
        dg = argv[argv.index('--digest') + 1] if '--digest' in argv[:-1] else None
        ids = [a for i, a in enumerate(argv[argv.index('--status') + 1:], argv.index('--status') + 1) if not a.startswith('-') and argv[i - 1] != '--digest']
        for line in status(ids, dg):
            print(line)
        return 0
    path = next((a for a in argv if not a.startswith('-')), DEFAULT)
    try:
        text = open(path, encoding='utf-8').read()
    except OSError:
        print(f'questions_check: no {path}')
        return 0
    flags, notes = check(text)
    for f in flags:
        print('  ' + f)
    if '--explain' in argv:
        for n in notes:
            print('  note: ' + n)
    return 1 if flags else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
