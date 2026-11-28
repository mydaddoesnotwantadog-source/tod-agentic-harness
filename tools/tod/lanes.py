#!/usr/bin/env python3
"""Tod's lane check (docs/playbook.md §4, The lane loop). Python 3 standard library only.

    python3 tools/tod/lanes.py [--handoff FILE] [--hours 3] [--idle 600]
    python3 tools/tod/lanes.py --playbook-hash     # just the hash an overview page's footer carries
    python3 tools/tod/lanes.py --tier <Name>       # on a helper's ready line: tier.py on its branch against its brief's Tier
    python3 tools/tod/lanes.py --check-handoff     # the pre-commit hook: the staged handoff against git and the clock
    python3 tools/tod/lanes.py --merge-check       # during a merge of the ship branch into the working branch

Every project value (branches, the handoff, the scratch folder, app files, the lane count) is tod.config.json's
(tools/harness/todconfig.py; docs/config.md).

Prints, in one screen:
  - local agents: every subagent transcript written in the last --hours, its label and how long since it last grew
    (IDLE? past --idle seconds: finished, or stalled if it never reported);
  - heavy local jobs: node, chromium and python processes with their running time (Linux /proc; elsewhere `ps`);
  - the handoff's lane table and its "Ready to start" list;
  - the child sessions named in the lane table, for Tod to poll with get_session (a script can't); TIER BELOW DIFF for a
    helper whose brief's tier misses a trigger its diff hits (tier.py), and BRIEF WITHOUT TRIPWIRE;
  - the newest tripwire run, and SEAM for a release whose side-by-side builder branches meet in one app file with
    no run covering it (Tod's ship tripwire runs only there: TOD.md, Red team);
  - a stale line when an overview page (config `overview`) no longer matches the playbook: its footer's
    "Matches playbook: <hash>" is a hash of the playbook's headings and its retro-log line count.
Then the questions Tod answers before ending a turn.
"""
import argparse, calendar, glob, hashlib, json, os, re, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'harness'))
import todconfig

CFG = todconfig.load()               # TOD_REPO: a stand-in repository (tests)
REPO = CFG.repo
BUILDERS = CFG['builder_lanes']      # builder lanes; a gate is not a builder
PLAYBOOK = CFG.path('playbook')
OVERVIEW = os.path.join(REPO, CFG['overview']) if CFG['overview'] else None
SCRATCH = CFG['scratch'].rstrip('/')
HANDOFF = CFG['handoff']
WORKING, SHIP = CFG['working_branch'], CFG['ship_branch']
WORKING_REF, SHIP_REF = CFG.ref('working_branch'), CFG.ref('ship_branch')
SIDE, GATE = CFG['side_branch_prefix'], CFG['gate_branch_prefix']
HELPER = CFG.helper_re()             # <Job>Tod, a trailing number allowed
SUFFIX = CFG['helper_suffix']
NON_BUILDERS = tuple(x + SUFFIX for x in CFG['non_builder_helpers'])   # GateTod, FullTod: no builder lane
ROADMAP = CFG.path('roadmap')
TOOL = lambda name: CFG.inst('tools/tod/' + name)
SESSION = r'session_[0-9A-Za-z]{20,}'


def sp(*parts):
    """A file in Tod's scratch folder."""
    return os.path.join(REPO, SCRATCH, *parts)


def ago(sec):
    sec = int(sec)
    return f'{sec}s' if sec < 120 else f'{sec // 60}m' if sec < 7200 else f'{sec // 3600}h{sec % 3600 // 60:02d}m'


# The handoff's "Ready to start" list: numbered items, each with its wrapped (indented) lines, blank lines between items
# allowed; a comment under the heading doesn't hide it. Only the comment may span lines: with the whole pattern dotall,
# the first item took the rest of the file; a pattern of single lines cut a loose or wrapped list to its first item.
READY_HEAD = r'(?:\*\*Ready to start\*\*|## Ready to start)[^\n]*\n+(?:(?s:<!--.*?-->)\s*)*'
READY = re.compile(READY_HEAD + r'((?:[ \t]*\d+\.[^\n]*(?:\n|$)(?:[ \t]+\S[^\n]*(?:\n|$)|[ \t]*\n(?=[ \t]*\d+\.))*)+)')
BUSY = {}   # what this run saw running or new, for the QUIET verdict (docs/heartbeat.md)


def checkouts():
    """This repository's checkouts: the one Tod runs in and its git worktrees (real paths)."""
    out = [REPO]
    for l in git('worktree', 'list', '--porcelain').splitlines():
        if l.startswith('worktree '):
            p = os.path.realpath(l[9:].strip())
            if p not in out:
                out.append(p)
    return out


def under(path, roots):
    return any(path == r or path.startswith(r + os.sep) for r in roots)


def agents(hours, idle):
    """This repository's subagent transcripts only (its checkouts' folders under ~/.claude/projects): another project's
    agents on the same machine are not this lane check's, and their labels are not shown."""
    home = os.path.expanduser('~/.claude/projects')
    now, rows = time.time(), []
    for root in checkouts():
        enc = re.sub(r'[^A-Za-z0-9]', '-', root)   # how Claude Code names a project's folder
        for f in glob.glob(os.path.join(home, enc, '*', 'subagents', '**', 'agent-*.jsonl'), recursive=True):
            try:
                m = os.path.getmtime(f)
            except OSError:
                continue
            if now - m > hours * 3600:
                continue
            label = os.path.basename(f)[6:-6]
            try:
                with open(f[:-6] + '.meta.json') as fh:
                    meta = json.load(fh)
                label = meta.get('description') or meta.get('label') or label
            except (OSError, ValueError):
                pass
            rows.append((now - m, label, os.path.getsize(f) // 1024))
    print('== local agents (this repository\'s transcripts written in the last %gh)' % hours)
    for age, label, kb in sorted(rows):
        print(f'  {"IDLE? " if age > idle else "active"} {label[:60]:60} last write {ago(age):>6} ago, {kb} KB')
    if not rows:
        print('  none')
    BUSY['agents'] = sum(1 for age, _, _ in rows if age <= idle)
    BUSY['idle_agents'] = sum(1 for age, _, _ in rows if age > idle)


def disk():
    # 2026-11-14: the disk filled (24 GB of review extractions in the session's scratch folders, days old, nothing cleaned
    # them), and commands began failing with "No space left on device". Warn early and name the cleanup.
    try:
        import shutil
        du = shutil.disk_usage(REPO)   # every platform (os.statvfs is POSIX only)
        free, usedb = du.free, du.used
    except (OSError, AttributeError, ValueError):
        return
    used = usedb / (usedb + free) if usedb + free else 0  # as df's Use%: the session's allowance is used plus available, not the volume
    if used > 0.8 or free < 5 * 2**30:
        # Generic wording: the origin project's cleanup (review extractions in the scratch folders) means nothing elsewhere.
        tmp = os.environ.get('CLAUDE_CODE_TMPDIR') or tempfile.gettempdir()
        print(f'== DISK {used:.0%} used, {free / 2**30:.1f} GB free: remove worktrees of merged branches (git worktree list), '
              f'then helper scratch folders untouched for 6 hours (in {tmp})')


def deps():
    """Tod's checkout's installed packages behind its lockfile (2026-11-24: two test files failed at load on Tod's machine,
    a package missing though the manifest had it; read as a test failure until checked). Config: lockfile, commands.install."""
    lf = CFG['lockfile'] or {}
    if not lf.get('file') or not lf.get('installed'):
        return
    lock, inst = os.path.join(REPO, lf['file']), os.path.join(REPO, lf['installed'])
    try:
        if os.path.exists(lock) and (not os.path.exists(inst) or os.path.getmtime(lock) > os.path.getmtime(inst)):
            print(f"  INSTALL OWED: the installed packages are older than {lf['file']} here: run `{CFG['commands'].get('install') or 'the install command'}` before any test")
    except OSError:
        pass


JOB = re.compile(r'\b(node|chrom|python3?)\b')
NOT_A_JOB = re.compile(r'^(claude|mcp[\w.-]*|language_server[\w.-]*)$')   # by the program's own name, not a word in its path


def is_job(cmd):
    """A node, browser or python process that isn't this check, an agent runtime or a watcher."""
    args = cmd.split(' ')
    if NOT_A_JOB.match(os.path.basename(args[0])) or re.search(r'(?:^|[/ ])(?:lanes\.py|watch(?:_agents)?\.(?:py|sh))\b', cmd):
        return False
    return bool(JOB.search(os.path.basename(args[0]) + ' ' + cmd[:200]))


def etime(s):
    """ps's elapsed time, [[dd-]hh:]mm:ss (GNU and BSD), in seconds."""
    d, _, rest = s.rpartition('-')
    parts = [int(x) for x in rest.split(':')]
    while len(parts) < 3:
        parts.insert(0, 0)
    return (int(d) if d else 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def jobs():
    """This repository's heavy jobs: processes started inside one of its checkouts (Linux: /proc/<pid>/cwd). Without
    /proc (macOS), `ps` can't say where a process runs: those naming a checkout's path are listed, and the count is
    unknown, which the quiet verdict treats as not quiet."""
    disk()
    deps()
    print('== heavy local jobs (started in this repository)')
    roots = checkouts()
    out, known = [], True
    try:
        hz, up = os.sysconf('SC_CLK_TCK'), float(open('/proc/uptime').read().split()[0])
        for pid in filter(str.isdigit, os.listdir('/proc')):
            try:
                cmd = open(f'/proc/{pid}/cmdline', 'rb').read().replace(b'\0', b' ').decode(errors='replace').strip()
                start = int(open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()[19]) / hz
                cwd = os.path.realpath(os.readlink(f'/proc/{pid}/cwd'))
            except OSError:
                continue
            if cmd and int(pid) != os.getpid() and is_job(cmd) and under(cwd, roots):
                out.append((up - start, pid, cmd))
    except (OSError, ValueError, AttributeError):
        known = False
        try:
            r = subprocess.run(['ps', '-eo', 'etime=,pid=,args='], capture_output=True, text=True, timeout=20)
            if r.returncode:
                raise OSError(r.stderr.strip())
            for line in r.stdout.splitlines():
                try:
                    t, pid, cmd = line.strip().split(None, 2)
                    t = etime(t)
                except ValueError:
                    continue
                if is_job(cmd) and any(x in cmd for x in roots):
                    out.append((float(t), pid, cmd))
            print('  (no /proc: only processes whose command names this repository are listed; the count is unknown)')
        except (OSError, subprocess.SubprocessError):
            print('  (no /proc and no ps: the job list is unknown)')
    for t, pid, cmd in sorted(out, reverse=True)[:12]:
        print(f'  {ago(t):>6}  {pid:>7}  {cmd[:110]}')
    if not out and known:
        print('  none')
    BUSY['jobs'] = len(out)
    BUSY['jobs_unknown'] = not known
    # Gates and comparisons run on child machines; the coordinator's machine merges, ships and runs the red team. A rig
    # or an e2e suite on this machine (config heavy_job_pattern) is flagged so it moves to a child next time.
    rig = re.compile(CFG['heavy_job_pattern']) if CFG['heavy_job_pattern'] else None
    heavy = [cmd for _, _, cmd in out if rig and rig.search(cmd)]
    if heavy:
        print(f'  MOVE TO A CHILD: {len(heavy)} rig or e2e process(es) on Tod\'s machine (gates and comparisons run on child machines)')


def helper_of(row, table):
    """The helper a lane row names: the first column of a `| Child |` table, the second of a `| Lane | Helper |` one
    (the header decides, so a helper-like word in a lane label is never read as the helper)."""
    col = 0 if table.lstrip().startswith('| Child') else 1
    cells = row.strip().strip('|').split('|')
    return re.match(r'\s*\**(' + HELPER + r')\b', cells[col]) if len(cells) > col else None


def report_text(name, branch=None):
    """A helper's report: the working branch's copy, else its own branch's (pushed before its done line)."""
    rel = f'{SCRATCH}/{name.lower()}-report.md'
    try:
        with open(os.path.join(REPO, rel), encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return git('show', f'{CFG["remote"]}/{branch}:{rel}') if branch else ''


CHECKS_LINE = re.compile(r'^\W{0,3}CHECKS\s+\w+=', re.M)  # as tally.py reads it: up to three marks (a backtick, "- ") before it


def reports_without_checks(names):
    """Each report of a helper in the lane table, or added in the last 36 hours, that has no line starting "CHECKS <key>="
    as tally.py reads it (CLAUDE.md, Helpers: the report's last line). A gate reports by message and owes none."""
    recent = git('log', '--since=36 hours ago', '--diff-filter=A', '--name-only', '--format=', '--', SCRATCH + '/').split()
    files = {f'{SCRATCH}/{n.lower()}-report.md' for n in names} | {f for f in recent if f.endswith('-report.md')}
    for rel in sorted(files):
        if re.match(r'(?:re)?gate', os.path.basename(rel), re.I):
            continue
        # only a helper whose brief asks for the line owes it (builders and harness helpers; docs and measure don't);
        # a report with no brief to read is flagged, not skipped
        try:
            with open(os.path.join(REPO, rel[:-len('-report.md')] + '-brief.md'), encoding='utf-8', errors='replace') as f:
                if 'CHECKS tier=' not in f.read():
                    continue
        except OSError:
            pass
        try:
            with open(os.path.join(REPO, rel), encoding='utf-8', errors='replace') as f:
                text = f.read()
        except OSError:
            continue
        if not CHECKS_LINE.search(text):
            print(f'  REPORT WITHOUT CHECKS LINE: {rel}: ask its helper for it (CLAUDE.md, Helpers), or write it from the report')


def handoff(path):
    try:
        s = open(path).read()
    except OSError:
        print(f'== no handoff at {path}')
        return
    m = re.search(r'\*\*Last updated:\*\* (\d{4}-\d\d-\d\d \d\d:\d\d) UTC', s)
    if m:
        age = time.time() - calendar.timegm(time.strptime(m.group(1), '%Y-%m-%d %H:%M'))
        if age > CFG['heartbeat'].get('handoff_stale_minutes', 75) * 60:
            print(f'== HANDOFF STALE: last updated {ago(age)} ago. Rewrite its live sections from the current state; don\'t append rows')
    block, warn = handoff_truth(s)
    for line in block + warn:
        print(f'== HANDOFF CHECK: {line}')
    if any(l.startswith('Production says') for l in block):
        print(f'  fix: python3 {CFG.inst("tools/adopt.py")} . --restamp rewrites that line from the ship branch')
    BUSY['handoff_read'] = True
    print(f'== lanes ({os.path.relpath(path, REPO)})')
    table = re.search(r'\n(\| (?:Lane|Child) .*?)\n\n', s, re.S)
    print('  ' + table.group(1).replace('\n', '\n  ') if table else '  (no lane table)')
    ready = READY.search(s)
    print('== ready to start')
    print(ready.group(1).rstrip() if ready else '  (nothing listed)' if re.search(READY_HEAD, s) else '  (no "Ready to start" section)')
    # Idle lanes (the owner's rule, 2026-11-13: an open lane with buildable work is a mistake): builders working
    # against the lane count (config builder_lanes), and the roadmap's buildable steps waiting.
    rows = [r for r in (table.group(1).split('\n') if table else []) if r.startswith('|') and not r.startswith(('| Lane', '| Child', '|---')) and re.search(HELPER + r'\b', r)]  # any helper row, bold or not (2026-11-16)
    BUSY['helpers'] = len([r for r in rows if '(archived' not in r and '**Done**' not in r])
    busy = [r for r in rows if not any(x in r for x in NON_BUILDERS) and '(archived' not in r and '**Done**' not in r]  # gates and full-rig runs are not builders
    try:
        todo = sum(st.get('state') == 'todo' for ph in json.load(open(ROADMAP))['phases'] for st in ph['steps'])
    except (OSError, ValueError, KeyError):
        todo = None
    head = s[:s.find('\n## ')] if '\n## ' in s else s
    held = re.search(r'new lanes held[^.\n]*', head, re.I)  # the handoff's header: the plan's weekly limit at its warning, or the owner's pause
    if len(busy) < BUILDERS and held:
        print(f'== LANES HELD ({held.group(0).strip()}): {BUILDERS - len(busy)} of {BUILDERS} builder lanes free, {todo} todo steps; '
              'start nothing new until the owner says (playbook §4, Cost); check rate_limit_info in get_session')
    elif len(busy) < BUILDERS and todo:
        print(f'== IDLE LANES: {BUILDERS - len(busy)} of {BUILDERS} builder lanes free while the roadmap has {todo} todo steps: '
              f'start the next ones now (a brief per track, from {CFG.rel("roadmap")}), never wait for a report first')
    elif len(busy) < BUILDERS:
        # 2026-11-14: Tod left two or three lanes empty for about 50 minutes because no step was todo; every step left waited
        # on an owner answer. An answer that decides only when or how something turns on doesn't stop it being built behind
        # a switch that ships off, prototyped, or measured so the question has numbers.
        # Work that waits on the owner's answers may pause (owner): don't build out more options for an open question.
        # So no todo step is not by itself a reason to start option prep.
        print(f'== IDLE LANES: {BUILDERS - len(busy)} of {BUILDERS} builder lanes free and no todo step: start a real fix, a bug, '
              'or work the owner asked for; NOT more options, measures or polish for an open owner question, and no review or '
              'gate for a release of switches waiting on an answer (pause those until they answer; TOD.md, '
              'Keep the lanes full); an empty lane is fine when that is all that is ready')
    # The roadmap covers the whole plan (the owner's rule, 2026-11-13): a builder at work with no step naming it (`who`) is
    # a track missing from it (2026-11-14: four tracks were never added).
    try:
        whos = {st.get('who') for ph in json.load(open(ROADMAP))['phases'] for st in ph['steps']}
        for r in busy:
            name = helper_of(r, table.group(1))
            if name and name.group(1) not in {(w or '').split(' ')[0] for w in whos}:  # a who may carry a note: 'FixTod (round 2)'
                print(f'== ROADMAP GAP: {name.group(1)} is building and no roadmap step names it: add its step (roadmap_push.py set <id> active {name.group(1)}, or a new step)')
    except (OSError, ValueError, KeyError):
        pass
    tier_below(table.group(1) if table else '')
    working = sorted(set(re.findall(SESSION, '\n'.join(r for r in rows if '(archived' not in r and '**Done**' not in r))))
    if len(working) > BUILDERS + 1:
        print(f'== CHILD SESSIONS OVER THE CAP: {len(working)} working, at most {BUILDERS + 1} ({BUILDERS} builders plus one gate): '
              'start no new child until one ends')
    ids = sorted(set(re.findall(SESSION, table.group(1) if table else '')))
    print('== child sessions to poll (get_session; fetch their branches)')
    print('  ' + ('\n  '.join(ids) if ids else 'none in the lane table'))
    # The quiet pause (the owner's rule, 2026-11-20: a heartbeat with nothing at all happening may pause until the owner's
    # next message): the handoff's "This machine" section says "Heartbeat paused" while it holds.
    # Only the line itself counts (a note elsewhere may name it), and only a live row: a done or archived row's id isn't working.
    if re.search(r'^\s*[-*]?\s*Heartbeat paused since', s, re.M):
        tid = re.search(r'Heartbeat `([^`\s]+)`', s)
        tid = tid.group(1) if tid else 'the id in "This machine"'
        live = re.findall(SESSION, '\n'.join(r for r in rows if '(archived' not in r and '**Done**' not in r))
        if live:
            print(f'== HEARTBEAT PAUSED WHILE A HELPER WORKS: turn it back on now (update_trigger {tid} enabled true) and drop "Heartbeat paused" from the handoff')
        else:
            print(f'== heartbeat paused (quiet): any wake but its own turns it back on first (update_trigger {tid} enabled true), then drop the handoff\'s line')
    # A helper's brief asks for its own tripwire (2026-11-16: three briefs left it out, so Tod ran them by hand), or a
    # docs or measure brief says none is owed; a harness brief owes one too (2026-11-19: tier.py's first version, three silent misses).
    names = re.findall(r'^\|[^|]*\|\s*\**(' + HELPER + r')\b', table.group(1) if table else '', re.M)
    for n in names:
        f = sp(n.lower() + '-brief.md')
        try:
            b = open(f, encoding='utf-8').read()
        except OSError:
            print(f'  BRIEF MISSING: {n} ({os.path.relpath(f, REPO)})'); continue
        if not re.match(r'(?:Re)?Gate', n, re.I) and not re.search(r'tripwire', b, re.I):   # a gate owes no tripwire
            print(f'  BRIEF WITHOUT TRIPWIRE: {n}: add "your own tripwire ({CFG.inst("prompts/tripwire.md")})" to its checks (a harness change owes one too), or run it on its ready line')
        # A child runs on its own machine: a path on Tod's (its scratchpad) is a file it can't read (2026-11-23: a
        # brief pointed at Tod's scratchpad probes; caught by hand before the start). Put the file in the repo and name that.
        local = re.findall(r'(?:/private)?/tmp/claude-[^\s`)\]\'",;]*|/root/\.claude/[^\s`)\]\'",;]*', b)  # as brief.py's TOD_LOCAL
        if local:
            print(f'  BRIEF NAMES TOD\'S MACHINE: {n}: {local[0][:90]}: a child can\'t read it; commit the file under {SCRATCH}/ and name its repo path')
        # A brief changed after its helper started (the lane row names the commit it started from): the helper may never take
        # the change (2026-11-24: a step added by message mid-run was not built). Confirm from its ready line or
        # report that it took the change, then write the new commit in the lane row.
        row = next((r for r in rows if re.search(rf'^\|[^|]*\|\s*(?:\*\*)?{n}\b', r)), '')
        at = re.search(rf'/{re.escape(n.lower())}-brief\.md`\s*\(`([0-9a-f]{{7,40}})`', row)  # the first hash in the brackets: a note may follow it
        # The helper's report names the brief commit it finished against (its CHECKS line's brief=<hash>): equal to the
        # brief's latest commit, the change was taken; older, it was not.
        br = re.search(r'`(' + re.escape(SIDE) + r'[\w.-]+)`', row)
        took = re.search(CHECKS_LINE.pattern + r'.*?\bbrief=([0-9a-f]{7,40})\b', report_text(n, br.group(1) if br else None), re.M)
        if at or took:
            last = git('log', '-1', '--format=%h', 'HEAD', '--', os.path.relpath(f, REPO))
            same = lambda h: last.startswith(h) or h.startswith(last)
            if not last or took and same(took.group(1)):
                pass
            elif at and not same(at.group(1)):
                print(f'  BRIEF CHANGED SINCE START: {n}: started from {at.group(1)}, the brief is now {last}: confirm the helper took the change (its report\'s CHECKS line names brief={last}), then write {last} in its lane row')
            elif took:
                print(f'  BRIEF CHANGED SINCE START: {n}: its report finished against brief={took.group(1)}, the brief is now {last}: send it the steps it adds, or note each as not done')
    reports_without_checks(names)
    # Every helper is named in the handoff (running) or the archive (done) (2026-11-16: the handoff said "Done tonight: in the
    # archive" while 25 of the night's helpers were in neither).
    try:
        new = subprocess.run(['git', '-C', REPO, 'log', '--since=36 hours ago', '--diff-filter=A', '--name-only', '--format=',
                              '--', SCRATCH + '/'], capture_output=True, text=True, timeout=20).stdout.split()
        known = s.lower()
        try:
            known += open(CFG.path('handoff_archive'), encoding='utf-8').read().lower()
        except OSError:
            pass
        gone = sorted({os.path.basename(f)[:-len('-brief.md')] for f in new if re.search(re.escape(SUFFIX.lower()) + r'\d*-brief\.md$', f)} - {''})
        gone = [g for g in gone if g not in known]
        if gone:
            print(f'== HELPER NOT IN THE HANDOFF OR ARCHIVE: {", ".join(gone)}: add each to the lane table (running) or the archive\'s helpers list (done, with its cost)')
    except (OSError, subprocess.SubprocessError):
        pass


TRIGGERS = ('reach', 'layout', "what's drawn", 'tests', 'switch')


def brief_tier(text):
    """The brief's tier as brief.py writes it ('Tier: standard', 'Tier: the fast path, flip') and the triggers it names
    (Tod's 'expect the layout and tests triggers', or a 'full: reach, layout' tier)."""
    m = re.search(r'Tier: (the fast path, \w+|standard|full[^(.]*)', text)
    tier = (m.group(1).strip() if m else 'unknown').replace('the fast path, ', 'fast ')
    named = ' '.join(re.findall(r'expect the ([^.(]*?) triggers?', text)) + ' ' + (tier if tier.startswith('full') else '')
    return tier, {t for t in TRIGGERS if t in named}


def tier_below(table, only=None):
    """Each builder in the lane table whose branch has commits on its base: tier.py on base..branch, and a line when the
    brief's tier misses a trigger the diff hits (2026-11-19; CLAUDE.md, Verification tiers)."""
    for row in table.split('\n'):
        name = re.match(r'\|[^|]*\|\s*\**(' + HELPER + r')\b', row)
        br = re.search(r'`([^`]+)` (?:from|\(base) `([^`]+)`', row)  # `tod/x` from `y`, or `tod/x` (base `y`)
        if not name or not br or (NON_BUILDERS and name.group(1).startswith(NON_BUILDERS)) or only and name.group(1) != only:
            continue
        n, (branch, base) = name.group(1), br.groups()
        try:
            text = open(sp(n.lower() + '-brief.md'), encoding='utf-8').read()
        except OSError:
            print(f'  TIER CHECK SKIPPED: {n}: no brief'); continue
        # brief.py's own kind lines, not the words anywhere (2026-11-19: a builder brief saying "docs only" was skipped)
        # or a brief's title (`# XTod brief: … — harness only`).
        if not re.search(r'\bTier: (the fast|standard|full)', text) and (re.search(r'\b(This is harness only|Docs only|Measure only): ', text)
                or re.search(r'\A#[^\n]*(?:—|\s-)\s*(harness|docs|measure) only\s*$', text, re.M | re.I)):
            continue
        base = next((r for r in (base, f'{CFG["remote"]}/{base}') if git('rev-parse', '-q', '--verify', r + '^{commit}')), base)  # a base only on the remote (a gate branch)
        head = next((r for r in (f'{CFG["remote"]}/{branch}', branch) if git('rev-parse', '-q', '--verify', r + '^{commit}')), None)
        if not head or not git('rev-parse', '-q', '--verify', base + '^{commit}') or not git('rev-list', '-1', f'{base}..{head}'):
            if only: print(f'  {n}: no commits on {branch} past {base} yet')
            continue
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, 'tier.py'), base, head, '--json', '--repo', REPO],
                               capture_output=True, text=True, timeout=120)
            res = json.loads(r.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            print(f'  {n}: tier.py failed on {base}..{head}'); continue
        tier, named = brief_tier(text)
        miss = [t for t in res['triggers'] if t not in named]
        if tier.startswith('fast') and not res['tier'].startswith('fast'):
            print(f'== TIER BELOW DIFF: {n}: brief says {tier}, diff shows {res["tier"]}' + (f' ({res["not_shape"]})' if res.get('not_shape') else ''))
        elif miss:
            print(f'== TIER BELOW DIFF: {n}: brief says {tier}, diff shows {", ".join(miss)} (tier.py {base} {head})')
        elif only:
            print(f'  {n}: brief says {tier}; diff shows {res["tier"]}')


def questions():
    """Owner questions whose numbers no one else checked (questions_check.py; the retro of 2026-11-16, cause A): one line,
    then each split that doesn't add up. Answered and withdrawn entries are skipped."""
    sys.path.insert(0, HERE)
    import questions_check as q
    try:
        text = open(q.DEFAULT, encoding='utf-8').read()
    except OSError:
        return
    flags, _ = q.check(text)
    miss = [re.search(r'CHECK: (\S+)', f).group(1) for f in flags if f.startswith('OWNER QUESTION WITHOUT A CHECK')]
    if miss:
        print(f'== OWNER QUESTION WITHOUT A CHECK: {len(miss)}: {", ".join(miss)}: add "checked by <Name>" (a helper that '
              'did not build it) or "numbers unchecked" to each before it reaches the owner (questions_check.py --explain)')
    for f in flags:
        if not f.startswith('OWNER QUESTION WITHOUT A CHECK'):
            print(f'== {f}')


APP_PATHS = list(CFG['app_files']) + list(CFG['ship_only_files'])


def app_ahead():
    """When the working branch is not the ship branch, it carries docs and tooling; app files reach it only with a ship.
    2026-11-16: merging a builder branch cut from the release tree into the working branch brought a release's unshipped
    app code with it; caught at a conflict and aborted. A builder branch from a release tree reaches the working branch
    as its scratch files only (`git checkout <ref> -- <paths>`)."""
    if WORKING == SHIP or not APP_PATHS:
        return
    try:
        if subprocess.run(['git', '-C', REPO, 'rev-parse', '--abbrev-ref', 'HEAD'], capture_output=True, text=True).stdout.strip() != WORKING:
            return
        r = subprocess.run(['git', '-C', REPO, 'diff', '--name-only', SHIP_REF, 'HEAD', '--'] + [a for a in APP_PATHS if os.path.exists(os.path.join(REPO, a.rstrip('/'))) or '*' in a],
                           capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return
    if r.returncode:
        print(f'== APP FILES AHEAD: could not compare with {SHIP_REF} ({r.stderr.strip()[:120]}): fetch it, then check by hand')
        return
    out = r.stdout.split()
    if out:
        print(f'== APP FILES AHEAD OF {SHIP} on {WORKING}: {len(out)} ({", ".join(out[:5])}{" …" if len(out) > 5 else ""}): '
              f'a release tree\'s branch was merged here; undo it (only `{SCRATCH}/` paths come from a builder branch)')


def harness():
    """The harness change log (tools/harness/hlog.py): the last good state and the changes since; heal runs first at the heartbeat."""
    try:
        log = [json.loads(l) for l in open(CFG.path('harness_log')) if l.strip()]
    except OSError:
        print(f'== harness log: none yet ({CFG.rel("harness_log")}); the first `hlog.py begin` starts it'); log = []
    except ValueError:
        print(f'== harness log: unreadable ({CFG.rel("harness_log")}): a line is not JSON'); return
    good = [e for e in log if e.get('kind') == 'good']
    since = [e for e in log if e.get('kind') == 'begin' and (not good or e.get('t', '') > good[-1].get('t', ''))]
    print(f"== harness: last good {good[-1].get('t', '')[11:16] or '?' if good else 'never'}; {len(since)} change(s) since"
          + (f" (newest: {since[-1]['why'][:70]})" if since else '') + f'; heartbeat: python3 {CFG.inst("tools/harness/hlog.py")} heal first'
          + ('' if good else ' (heal has never run here: it records the first good state)'))
    # A key written twice in the switch registry: JS keeps the later one, so the earlier switch silently stops
    # existing (2026-11-17: one helper's key hid another's).
    registry = CFG['tier']['registry']
    if registry:
        try:
            reg = open(os.path.join(REPO, registry), encoding='utf-8').read()
            keys = re.findall(r'''^\s+['"]?([A-Z][A-Z0-9]{0,4})['"]?\s*:\s*\{''', reg, re.M)
            dup = sorted({k for k in keys if keys.count(k) > 1})
            if dup:
                print(f"== harness: SWITCH KEY REPEATED in {registry}: {', '.join(dup)} (the earlier one is lost; rename the new one)")
        except OSError:
            print(f'== harness: the switch registry {registry} (tier.registry) is not there')


TRIPWIRE_LOG = CFG.path('tripwire_log')
SHIP_SUBJECT = re.compile(CFG['ship_subject'])
# A merge on the ship branch's line that brings no builder's branch: the ship or working branch merged in, a gate branch's baseline.
NOT_BUILDER = re.compile(r"Merge (?:remote-tracking branch )?'?(?:%s/)?(?:%s\b|%s\b|%s)"
                         % (re.escape(CFG['remote']), re.escape(SHIP), re.escape(WORKING), re.escape(GATE)))
BRANCH = re.escape(SIDE) + r'[\w-]+(?:\.[\w-]+)*'   # a side branch's name: tod/<job>
STAMP = (CFG['tier'].get('stamp') or {})


def anc(a, b):
    """a is an ancestor of b (or the same commit)."""
    try:
        return subprocess.run(['git', '-C', REPO, 'merge-base', '--is-ancestor', a, b], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def merged_app_files(first, merge):
    """The app files a merge brought onto the ship branch's line; a stamped file (tier.stamp) only for a change beside
    its stamp line, which a builder re-stamps."""
    files = {f for f in git('diff', '--name-only', first, merge).splitlines() if CFG.is_app(f)}
    sf = STAMP.get('file')
    if sf and STAMP.get('line') and sf in files:
        line = re.compile(STAMP['line'])
        if not any(l[:1] in '+-' and not l.startswith(('+++', '---')) and not line.search(l[1:])
                   for l in git('diff', '-U0', first, merge, '--', sf).splitlines()):
            files.discard(sf)
    return files


def seams(prev, ship):
    """A release's seams (TOD.md, Red team; the owner's audit, 2026-11-19): two builder branches merged on the ship branch's line
    in prev..ship, built side by side (the later one's tip doesn't hold the earlier one's) and touching the same app file.
    Returns [(merge, merge, shared files)], each merge (name, index, merge commit, first parent, tip, files); empty for a
    single-branch release, or branches on different files, which owe no ship tripwire."""
    merges = []
    for row in git('log', '--first-parent', '--merges', '--reverse', '--format=%H%x09%P%x09%s', f'{prev}..{ship}').splitlines():
        h, parents, subj = (row.split('\t') + ['', ''])[:3]
        p = parents.split()
        if len(p) < 2 or NOT_BUILDER.match(subj):
            continue
        name = re.search(re.escape(SIDE) + r'[\w.-]+', subj) or re.search(r'\w+' + re.escape(SUFFIX) + r'\b', subj)
        merges.append((name.group(0) if name else h[:8], len(merges), h, p[0], p[1], merged_app_files(p[0], h)))
    return [(m1, m2, sorted(m1[5] & m2[5])) for i, m1 in enumerate(merges) for m2 in merges[i + 1:]
            if m1[5] & m2[5] and not anc(m1[4], m2[4])]


def names(h, text):
    """text names commit h: some hash in it is h, shorter or longer (a row may write 7 characters where git prints 8)."""
    return any(x.startswith(h) or h.startswith(x) for x in re.findall(r'\b[0-9a-f]{7,40}\b', text))


def ranges_of(rows):
    """Every `a..b` commit range in log rows, with the row's time: [(unix time, a, b)]. A row's time is its first
    YYYY-MM-DD[T ]HH:MM, a typed 'HH:Mx' read as its start; a row without one is skipped."""
    out = []
    for l in rows:
        m = re.search(r'(\d{4}-\d\d-\d\d)[T ](\d\d:\d[\dx])', l)
        if m:
            t = calendar.timegm(time.strptime(f'{m.group(1)} {m.group(2).replace("x", "0")}', '%Y-%m-%d %H:%M'))
            out += [(t, a, b) for a, b in re.findall(r'\b([0-9a-f]{7,40})\.\.([0-9a-f]{7,40})\b', l)]
    return out


def preship_rows():
    """The ledger's pre-ship review rows (templates/ledger.md: one row per large-model review; its question says pre-ship)."""
    try:
        with open(CFG.path('ledger'), encoding='utf-8') as f:
            return [r for r in f if r.startswith('| 20') and re.search(r'pre-ship', (r.split('|') + ['', ''])[2], re.I)]
    except OSError:
        return []


def side_refs(prefix):
    """The remote's branches whose name starts with prefix (a prefix need not end in a slash: for-each-ref's own pattern
    matches only whole path parts)."""
    head = CFG['remote'] + '/'
    return [r for r in git('for-each-ref', '--format=%(refname:short)', f'refs/remotes/{CFG["remote"]}/').split()
            if r.startswith(head + prefix)]


def tripwire():
    """The newest tripwire (prompts/tripwire.md; each run logged in the tripwire log), and each release with a seam (seams(),
    above) that neither a pre-ship review in the ledger nor a logged run covers: each ship on the ship branch since the log
    began, and each gate branch after production. A single-branch release or a release commit owes none; a seam release
    with a pre-ship review owes none (its lenses carry the seam question: 0 real defects in 8 seam runs beside one).
    Then the review prompts owed and gone stale."""
    print(f'== Tripwire: a {CFG["models"].get("tripwire", "second-model")} subagent, each helper on its own diff; Tod on commits after it and on a seam release with no pre-ship review ({CFG.inst("prompts/tripwire.md")}); log each run in {CFG.rel("tripwire_log")}')
    try:
        raw = open(TRIPWIRE_LOG).read().splitlines()
    except OSError:
        raw = []
    # a time given as a range ("10:5xZ") reads as its start (2026-11-14: such rows were skipped, hiding the newest run)
    lines = [re.sub(r'^(- \d{4}-\d\d-\d\dT\d\d:\d)xZ ', r'\g<1>0Z ', l) for l in raw]
    bad = [l for l in lines if l.startswith('- 20') and not re.match(r'- \d{4}-\d\d-\d\dT\d\d:\d\dZ ', l)]
    lines = [l for l in lines if re.match(r'- \d{4}-\d\d-\d\dT\d\d:\d\dZ ', l)]
    for l in bad:
        print(f'  UNREAD ROW (time not YYYY-MM-DDTHH:MMZ): {l[:90]}')
    # 2026-11-16: a child's report gave its row as 11:30Z at 11:03; a future row would read as the newest run for an hour
    for l in lines:
        if calendar.timegm(time.strptime(l[2:19], '%Y-%m-%dT%H:%MZ')) > time.time() + 120:
            print(f'  FUTURE ROW (later than the clock: write the time from date -u): {l[:90]}')
    if lines:
        last = max(lines)
        t = calendar.timegm(time.strptime(last[2:19], '%Y-%m-%dT%H:%MZ'))
        print(f'  last: {ago(time.time() - t)} ago: ' + re.sub(r'^- \S+Z (?:· )?', '', last)[:110])
    else:
        print('  none logged')
    logged = ' '.join(lines)
    # ships since the log began, each with the ship before it on the ship branch's line
    if not git('rev-parse', '-q', '--verify', SHIP_REF + '^{commit}'):
        print(f'  SEAM CHECK BLIND: {SHIP_REF} does not resolve (fetch it): no release was checked for a seam')
    since = min(lines)[2:19].replace('Z', ':00Z') if lines else '24 hours ago'
    recent = set(git('log', SHIP_REF, '--first-parent', f'--since={since}', '--format=%h').split())
    ships = [r.split(' ', 2) for r in git('log', SHIP_REF, '--first-parent', '--format=%h %ct %s').splitlines()
             if r.count(' ') > 1 and SHIP_SUBJECT.match(r.split(' ', 2)[2])]
    # each logged range with its row's time: only a run or a review logged after the ship before can cover a release's merges
    preship = preship_rows()
    ranges = ranges_of(lines) + ranges_of(preship)
    # each release: (its commit, the ship before it, its name); then each gate branch after production (not yet shipped)
    todo = [(h, prev, subj.split(':')[0][:40]) for (h, _, subj), prev in zip(ships, ships[1:]) if h in recent]
    prod = git('log', '-1', '--format=%h %ct', SHIP_REF).split()
    for ref in side_refs(GATE) if len(prod) == 2 else []:
        if git('rev-parse', ref) != git('rev-parse', SHIP_REF) and anc(SHIP_REF, ref):
            todo.insert(0, (git('rev-parse', '--short=8', ref), prod, ref.split(CFG['remote'] + '/', 1)[1]))
    for h, prev, rel in todo:
        if names(h, logged) or any(names(h, r) for r in preship):  # a run or a review that names the release's commit
            continue
        meet = seams(prev[0], h)
        if not meet:
            continue
        first, last = min((m[0] for m in meet), key=lambda m: m[1]), max((m[1] for m in meet), key=lambda m: m[1])
        # a run or review whose range holds the release (a ship diff names the ship's head, which may be after the release
        # commit), or one on the assembly from before the first seam merge through the last (an hour's slack for a typed time)
        if any((anc(a, h) and anc(h, b) and a != h) or (anc(a, first[3]) and anc(last[2], b))
               for t, a, b in ranges if t >= int(prev[1]) - 3600):
            continue
        where = '; '.join(f'{m1[0]} and {m2[0]} in {", ".join(f[:3])}' + (' …' if len(f) > 3 else '') for m1, m2, f in meet[:3])
        print(f'  SEAM: {rel} ({h}) has no pre-ship review: one seam tripwire is owed ({where}): '
              f'run it on {first[3][:8]}..{last[2][:8]}, asked where they meet')
    rt = CFG['red_team']
    review_prompts_owed(rt.get('prompts_owed_hours', 48))
    try:  # an open prompt gone stale: its code moved, its branch moved, or unpasted for days (the owner's rule, 2026-11-24)
        r = subprocess.run([sys.executable, os.path.join(HERE, 'prompts_stale.py')], capture_output=True, text=True, timeout=60,
                           env={**os.environ, 'TOD_REPO': REPO})
        for l in r.stdout.splitlines():
            print('  ' + l)
        if r.returncode != 0:  # a crash prints nothing on stdout: never read as "no stale prompts" (Tod's tripwire)
            print(f'  prompts_stale.py failed ({r.returncode}): {r.stderr.strip()[-200:]}: check the open review prompts by hand')
    except (OSError, subprocess.SubprocessError):
        print('  prompts_stale.py failed: check the open review prompts by hand')


def review_prompts_owed(hours=48):
    """Each builder branch merged on the ship branch's line in the last `hours` that no review prompt names (CLAUDE.md,
    Red team: a second-vendor prompt for each finished builder branch). 2026-11-24: ten builder branches of three releases
    went without one for five hours, while the check above listed only owed pre-ship reviews. An answer or its check
    names a branch without asking about it, so only the prompts count (<review_prompts>/*.md but *.answer.md and
    *.verified.md). Silent while the project keeps no review prompts (the folder isn't there)."""
    folder = CFG.path('review_prompts')
    if not os.path.isdir(folder):
        return
    names = set()
    for subj in git('log', SHIP_REF, '--first-parent', '--merges', f'--since={hours} hours ago', '--format=%s').splitlines():
        if NOT_BUILDER.match(subj) or re.match(r"Merge (?:branch )?'?" + re.escape(CFG['assembly_branch_prefix']), subj):
            continue
        # every branch the merge names before its description: "Merge tod/a (with tod/b, tod/c): ..." (Tod's tripwire)
        names.update(n for n in re.findall(BRANCH, subj.split(': ', 1)[0]) if not n.startswith(GATE))
    text = ''
    for f in glob.glob(os.path.join(folder, '*.md')):
        if not f.endswith(('.answer.md', '.verified.md')):
            try:
                with open(f, encoding='utf-8', errors='replace') as fh:
                    text += fh.read() + '\n'
            except OSError:
                pass
    owed = sorted(n for n in names if not re.search(r'(?<![\w.-])' + re.escape(n) + r'(?![\w-]|\.\w)', text))
    if owed:
        print(f'  REVIEW PROMPT OWED ({len(owed)} merged builder branch(es) no prompt names): {", ".join(owed)}'
              f' -> write one in {CFG.rel("review_prompts")}/ and list it in open.txt (one prompt can cover several)')


def git(*args):
    try:
        return subprocess.run(['git', '-C', REPO, *args], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''

def has_change(base, ref, f):
    """True when HEAD already holds ref's change to f since base: every code line the branch added (comment-only lines aside,
    since those get reworded at a merge) is in HEAD's copy. Additive harness changes are the common case; a removal isn't checked."""
    head = set(l.strip() for l in subprocess.run(['git', '-C', REPO, 'show', f'HEAD:{f}'], capture_output=True, text=True, timeout=20).stdout.splitlines())
    d = subprocess.run(['git', '-C', REPO, 'diff', '-U0', base, ref, '--', f], capture_output=True, text=True, timeout=20).stdout
    for l in d.splitlines():
        if l.startswith('+') and not l.startswith('+++'):
            t = l[1:].strip()
            if t and not t.startswith(('//', '#', '*', '/*')) and t not in head:
                return False
    return True

NOW_SLACK = 15 * 60  # a boundary writes the page's line and the handoff in either order, minutes apart


def live_now():
    """The live page's "now" line as last written by roadmap_push.py now (the local copy; silent when the project
    publishes no live page). Stale when:
    - the handoff was rewritten after it, a quiet heartbeat's restamp aside (2026-11-19: the page read a morning line through
      the owner's evening answers, while the age flag fired every quiet hour, when the line was still true, and was skipped);
    - it's 30+ min old while a child works (2026-11-14: 39 min unseen while two children finished)."""
    p = sp('.roadmap-out', 'run-now.json')
    try:
        import json, datetime
        t = json.load(open(p)).get('updated')
        ts = datetime.datetime.strptime(t, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
    except Exception:
        return
    age = (time.time() - ts) / 60
    hm = lambda s: time.strftime('%H:%M', time.gmtime(s))
    fix = 'roadmap_push.py now "<text>", then send it to the page'
    last = 0
    for l in git('log', '-50', '--format=%ct %s', '--', HANDOFF).splitlines():
        c, _, subj = l.partition(' ')
        if c.isdigit() and 'quiet heartbeat' not in subj.lower():
            last = int(c)
            break
    try:
        s = open(os.path.join(REPO, HANDOFF), encoding='utf-8').read()
        table = re.search(r'\n(\| (?:Lane|Child) .*?)\n\n', s, re.S)
        working = bool(table and re.search(SESSION, table.group(1)))
    except OSError:
        working = False
    if last > ts + NOW_SLACK:
        print(f'== LIVE PAGE "NOW" STALE: the handoff was rewritten at {hm(last)} UTC, after the page\'s line ({hm(ts)} UTC): {fix}')
    elif working and age >= 30:
        print(f'== LIVE PAGE "NOW" STALE ({age:.0f} min, a child working): {fix}')



def roadmap_reflow():
    """roadmap.json not in roadmap_push.py's own format (indent 2, ensure_ascii off): a hand-made json.dump with another
    indent reflowed the whole file (2026-11-14, again 2026-11-23). Reads the file itself, so a committed reflow is caught
    too and a large real edit isn't flagged (2026-11-23 tripwire). Change steps with roadmap_push.py set/add/detail."""
    import json
    try:
        t = open(ROADMAP, encoding='utf-8').read()
        ok = t == json.dumps(json.loads(t), ensure_ascii=False, indent=2) + '\n'
    except (OSError, ValueError):
        return
    if not ok:
        print(f'== ROADMAP REFLOWED: {CFG.rel("roadmap")} is not in roadmap_push.py\'s format: resave it '
              f'(python3 {TOOL("roadmap_push.py")} resave); change steps with roadmap_push.py set/add/detail, never a hand-made json.dump')


def quiet():
    """The quiet verdict (docs/heartbeat.md, Quiet pause): QUIET when this run saw no active subagent, no heavy job, no live
    helper row, and no commit since the handoff's last commit but restamps of it. It can't see a scheduled wake-up or a
    release waiting to ship: the line says so. NOT QUIET names each reason."""
    why = []
    for k, what in (('agents', 'active subagent(s)'), ('jobs', 'heavy local job(s)'), ('helpers', 'helper row(s) in the lane table')):
        if BUSY.get(k):
            why.append(f'{BUSY[k]} {what}')
    if BUSY.get('jobs_unknown'):
        why.append('the job list is unknown on this system (no /proc): check by hand that no rig is running')
    if not BUSY.get('handoff_read'):
        why.append('no handoff was read, so no lane table')
    def run(*a):   # a git failure is a reason, never "nothing new"
        try:
            r = subprocess.run(['git', '-C', REPO, *a], capture_output=True, text=True, timeout=20)
            return r.stdout if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None
    last = (run('log', '-1', '--format=%H', '--', HANDOFF) or '').strip()
    if not last:
        why.append('the handoff has never been committed (or git log failed)')
    else:
        # heal's own good-state commit is not news: heal runs first every heartbeat, so it would keep every quiet hour
        # from reading as quiet
        new, dirty = run('log', '--format=%h %s', '--invert-grep', '--grep=^Harness self-test ok', f'{last}..HEAD'), run('status', '--porcelain')
        if new is None or dirty is None:
            why.append('git failed: can\'t tell what is new')
        else:
            new, dirty = [l for l in new.splitlines() if l.strip()], [l for l in dirty.splitlines() if l.strip()]
            if new:
                why.append(f'{len(new)} commit(s) since the handoff was last committed (newest: {new[0][:60]})')
            if dirty:
                why.append(f'{len(dirty)} uncommitted file(s)')
    # a gate branch after production that the handoff's Releases section doesn't name as held: something waits to ship
    try:
        with open(os.path.join(REPO, HANDOFF), encoding='utf-8') as f:
            hand = f.read()
    except OSError:
        hand = ''
    rel = hand.split('\n## Releases', 1)[1].split('\n## ', 1)[0] if '\n## Releases' in hand else ''
    prod = git('rev-parse', '-q', '--verify', SHIP_REF + '^{commit}')
    for ref in side_refs(GATE) if prod else []:
        name = ref.split(CFG['remote'] + '/', 1)[1]
        if git('rev-parse', ref) != prod and anc(SHIP_REF, ref) and not any(
                re.search(r'\b(?:held|parked|waits|waiting)\b', l, re.I) for l in rel.splitlines() if f'`{name}`' in l):
            why.append(f'{name} is ahead of {SHIP}: a release waits to ship (or name it held under "## Releases")')
    idle = BUSY.get('idle_agents', 0)
    if why:
        print('== NOT QUIET: ' + '; '.join(why))
    else:
        print('== QUIET: nothing running here and nothing new since the handoff\'s last commit'
              + (f' ({idle} subagent transcript(s) idle: finished, or stalled if one never reported: check before pausing)' if idle else '')
              + '. If nothing is ready to ship and '
              f'no wake-up is scheduled: the quiet pause ({CFG.inst("docs/heartbeat.md")})')


def shipped_version():
    """The version on the ship branch (config `version`: a JSON file and its key), or None."""
    v = CFG['version'] or {}
    if not v.get('file'):
        return None
    try:
        data = json.loads(git('show', f'{SHIP_REF}:{v["file"]}') or '{}')
        return data.get(v.get('key') or 'version') if isinstance(data, dict) else None   # valid JSON that is no object: no version
    except ValueError:
        return None


def roadmap_stuck():
    """A roadmap step in 'checking' or 'active' that nothing holds: its `who` names neither a helper in the handoff's lane
    table nor a release later than production (2026-11-24: four switches, built and reviewed, sat in 'checking' under
    "Tod" for a week waiting on a measurement nobody asked for; one step stayed 'checking' after it shipped on; an owner
    question sat there as "your call"). Set it done, todo, owner or later."""
    import json
    try:
        d = json.load(open(ROADMAP, encoding='utf-8'))
        hand = open(os.path.join(REPO, HANDOFF), encoding='utf-8').read()
    except (OSError, ValueError):
        return
    lanes = re.search(r'^## Children\n(.*?)(?=^## |\Z)', hand, re.M | re.S)  # the lane table only (Tod's tripwire: another numbered table)
    helpers = {m.group(1) for m in re.finditer(r'^\|\s*\d+\s*\|\s*[`*_]*(\w+' + re.escape(SUFFIX) + r'\w*)[`*_]*\s*\|', lanes.group(1) if lanes else '', re.M)}
    ver = lambda v: tuple(int(x) for x in v.split('.'))
    try:
        live = ver(shipped_version())
    except (ValueError, TypeError, AttributeError):
        live = (0, 0, 0)
    stuck = []
    for ph in d.get('phases', []):
        for st in ph.get('steps', []):
            if st.get('state') not in ('checking', 'active'):
                continue
            who = str(st.get('who') or '')
            if any(re.search(r'\b' + re.escape(h) + r'\b', who) for h in helpers):
                continue
            if any(ver(v) > live for v in re.findall(r'\bv(\d+\.\d+\.\d+)\b', who)):
                continue
            stuck.append(f"{st.get('id')} ({st.get('state')}, who: {who or 'nobody'})")
    if stuck:
        print(f'== ROADMAP STEP STUCK ({len(stuck)}): checking or active, but no helper in the lane table or release after production holds it: '
              + '; '.join(stuck[:8]) + (' …' if len(stuck) > 8 else '') + ' -> roadmap_push.py set <id> done|todo|owner|later, or start its helper')


def stranded():
    """Rig files (tier.rig: the comparison harness's folders) that exist only on a side branch pushed in the last 24 h
    (2026-11-14: two helpers' sweeps lived only on held branches while the gate brief named them). A file a child added to
    the rigs comes onto the working branch at its done line, whether or not its app change ships (logged: hlog.py begin)."""
    rigs = [r for r in (CFG['tier']['rig'] or []) if r]
    if not rigs:
        return
    here = set(git('ls-tree', '-r', '--name-only', 'HEAD', '--', *rigs).splitlines())
    refs = [l for l in git('for-each-ref', '--format=%(refname:short) %(committerdate:unix)', f'refs/remotes/{CFG["remote"]}/').splitlines()
            if l.startswith(f'{CFG["remote"]}/{SIDE}')]
    out = []
    # A branch built and deliberately not shipped (an option tried and not offered) is named, with why, in
    # <scratch>/not-shipping.txt ("tod/<name> <why>"), and left out here.
    try:
        skip = {l.split()[0] for l in open(sp('not-shipping.txt'), encoding='utf-8') if l.strip() and not l.startswith('#')}
    except OSError:
        skip = set()
    for line in refs:
        try:
            ref, t = line.rsplit(' ', 1)
        except ValueError:
            continue
        short = ref.split(CFG['remote'] + '/', 1)[-1]
        if time.time() - int(t) > 86400 or short.startswith(GATE) or short in skip:
            continue
        only = [f for f in git('ls-tree', '-r', '--name-only', ref, '--', *rigs).splitlines() if f not in here]
        if only:
            out.append(f'  {ref}: {len(only)} file(s), e.g. {only[0]}')
        # A change to a rig file both trees have (2026-11-14: a branch's registry entries never reached the working branch,
        # so a gate classified with a scratch registry): changed on the branch since it left the working branch's line,
        # and the working branch's copy is not the branch's.
        base = git('merge-base', 'HEAD', ref).strip()
        if base:
            for f in git('diff', '--name-only', base, ref, '--', *rigs).splitlines():
                if f in here and f not in only and not has_change(base, ref, f):
                    out.append(f'  {ref}: changes {f}, not on {WORKING} (bring the change over, logged, or merge)')
    if out:
        print(f'== HARNESS ON A BRANCH ONLY (bring it onto {WORKING}, logged, at the child\'s done line; a gate brief may name it):')
        for o in out[:8]:
            print(o)


def boot():
    """A new machine since the last check (the container was replaced or resumed from a pause): log it, say what to do.
    Restarts can't be prevented (retro log 2026-11-07); this makes each one cost minutes, not a missed hour. Linux only."""
    d = os.path.expanduser('~/.cache/tod')
    seen = os.path.join(d, 'boot_id')
    try:
        os.makedirs(d, exist_ok=True)
        now = open('/proc/sys/kernel/random/boot_id').read().strip()
        last = open(seen).read().strip() if os.path.exists(seen) else None
        if now == last:
            return
        kernel = os.uname().release
        up = float(open('/proc/uptime').read().split()[0])
        at = time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() - up))
        prev = open(os.path.join(d, 'kernel')).read().strip() if os.path.exists(os.path.join(d, 'kernel')) else '?'
        with open(os.path.join(d, 'restarts.log'), 'a') as f:
            f.write(f'{at} UTC boot {now[:8]} kernel {kernel} (was {prev})\n')
        open(seen, 'w').write(now); open(os.path.join(d, 'kernel'), 'w').write(kernel)
    except (OSError, ValueError, AttributeError):
        return
    if last is None:
        return
    print(f'== MACHINE RESTARTED at {at} UTC (kernel {kernel}{", new" if kernel != prev else ", same"}; log ~/.cache/tod/restarts.log)')
    print('  git status in each worktree and commit; resume each workflow (resumeFromRunId); recreate any scratch worktree;')
    print('  restart any background job the notice listed as stopped.')


PRODUCTION = re.compile(r'Production: v?([\w.+-]+)\*\* \(([^\s`]+) `([0-9a-f]{7,40})`')


def production_ok(said, head):
    """The Production line's hash is the ship branch's head; or, where the ship branch is also the working branch (the
    handoff's own commit moves its head), an ancestor of it with no app file changed since: the last ship."""
    if head.startswith(said):
        return True
    if WORKING != SHIP or not git('rev-parse', '-q', '--verify', said + '^{commit}') or not anc(said, SHIP_REF):
        return False
    paths = [a for a in APP_PATHS if '*' in a or os.path.exists(os.path.join(REPO, a.rstrip('/')))]
    return not git('log', '-1', '--format=%h', f'{said}..{SHIP_REF}', '--', *paths) if paths else True


def handoff_truth(s, committing=False):
    """Claims in the handoff checked against git (retro 2026-11-07: a handoff patched, never rewritten).
    Returns (blocking, warnings). Blocking: the Production line disagrees with the ship branch; at commit time,
    "Last updated" not bumped in the last 20 minutes. Warnings: a lane row whose branch is already merged; a promise
    with no holder; a ship branch that doesn't resolve (the Production line then goes unchecked, and says so)."""
    block, warn = [], []
    m = PRODUCTION.search(s)
    real_v = shipped_version()
    real_h = git('rev-parse', '-q', '--verify', SHIP_REF + '^{commit}')
    if not m:
        block.append(f'no "**Production: vX.Y.Z** ({SHIP} `hash`" line')
    elif not real_h:
        warn.append(f'{SHIP_REF} does not resolve (no remote yet, or not fetched): the Production line is unchecked')
    elif not production_ok(m.group(3), real_h) or (real_v and m.group(1) != str(real_v).lstrip('v')):
        block.append(f'Production says v{m.group(1)} at {m.group(3)}; {SHIP_REF} is ' + (f'v{real_v} ' if real_v else '') + f'at {real_h[:7]}')
    u = re.search(r'\*\*Last updated:\*\* (\d{4}-\d\d-\d\d \d\d:\d\d) UTC', s)
    if not u:
        block.append('no "**Last updated:** YYYY-MM-DD HH:MM UTC" line')
    elif committing and time.time() - calendar.timegm(time.strptime(u.group(1), '%Y-%m-%d %H:%M')) > 20 * 60:
        block.append(f'"Last updated" ({u.group(1)} UTC) not bumped: rewrite the live sections and set the time')
    table = re.search(r'\n(\| (?:Lane|Child) .*?)\n\n', s, re.S)
    for b in sorted(set(re.findall(r'(?<!base )(?<!from )`(' + re.escape(SIDE) + r'[\w.-]+)`', table.group(1) if table else '')) - {WORKING, SHIP}):
        if git('rev-parse', '--verify', '-q', f'{CFG["remote"]}/{b}') and anc(f'{CFG["remote"]}/{b}', WORKING_REF):
            warn.append(f'lane row {b}: its branch is merged into {WORKING}; if that child is done, drop the row')
    # A promise to the owner ("built as recommended unless you say no") must name who holds it: a child or the version
    # that shipped it (retro 2026-11-07: a hold was promised at 08:22 and sat unowned until 12:59).
    fo = s.split('## For the owner', 1)[1].split('\n## ', 1)[0] if '## For the owner' in s else ''
    for para in re.split(r'\n(?=\d+\. |\*\*|- )', fo):
        if re.search(r'unless you say|built that way|being built', para, re.I) and \
                not re.search(r'\b[A-Z]\w*' + re.escape(SUFFIX) + r'\b|\bv\d+\.\d+\.\d+\b|\bBuilt as\b|\bbuilt in v', para):
            warn.append('For the owner: a promise with no holder (name the child or the version): ' + ' '.join(para.split())[:90])
    return block, warn


def playbook_hash():
    """8 hex digits of the playbook's headings (lines starting with #) plus the number of lines in its retro log."""
    lines = open(PLAYBOOK, encoding='utf-8').read().splitlines()
    heads, retro, n = [], False, 0
    for line in lines:
        if line.startswith('#'):
            heads.append(line.rstrip())
            retro = 'retro log' in line.lower()
        elif retro and line.startswith('- '):
            n += 1
    return hashlib.sha256(('\n'.join(heads) + f'\nretro lines {n}').encode()).hexdigest()[:8]


def overview():
    """An overview page kept beside the playbook (config `overview`; none by default) says which playbook it matches."""
    if not OVERVIEW:
        return
    try:
        h = playbook_hash()
    except OSError:
        print(f'== no playbook at {os.path.relpath(PLAYBOOK, REPO)}')
        return
    try:
        m = re.search(r'Matches playbook:\W*([0-9a-f]{6,})', open(OVERVIEW, encoding='utf-8').read())
    except OSError:
        m = None
    if not m or m.group(1) != h:
        print(f'== {CFG["overview"]} is stale: the playbook changed; update the page and its hash')
        print(f'  Matches playbook: {h}')


def merge_check():
    # 2026-11-14: an assembly built on the ship branch merges child branches cut from an older working branch, so the ship
    # branch carries their older copies of CLAUDE.md, the playbook, briefs and reports. Merging it back, git applied those
    # as changes: CLAUDE.md and the gate brief rolled back, ten briefs deleted, three harness-log entries dropped, with no conflict.
    # A path outside the app that the merge deletes, or where the working branch has lines the staged result lacks, is listed.
    if not git('rev-parse', '-q', '--verify', 'MERGE_HEAD'):
        print('merge-check: no merge in progress'); return 0
    tests = CFG['tier']['tests'] or 'tests/'
    bad = []
    for row in git('diff', '--cached', '--name-status', 'HEAD').splitlines():
        st, _, path = row.partition('\t')
        if not path or todconfig.match(path, APP_PATHS) or path.startswith(tests):
            continue
        if st.startswith('D'):
            bad.append(f'deleted: {path}'); continue
        if st.startswith('M'):
            show = lambda ref: set(subprocess.run(['git', '-C', REPO, 'show', f'{ref}:{path}'], capture_output=True, text=True, errors='replace').stdout.splitlines())
            ours, staged = show('HEAD'), show('')
            # Only our own lines since the merge base can be rolled back; a line the base had that theirs changed is their edit.
            mb = git('merge-base', 'HEAD', 'MERGE_HEAD')
            based = show(mb) if mb else set()
            lost = [l for l in ours - staged - based if l.strip()]
            if lost:
                bad.append(f'rolled back: {path} ({len(lost)} of our lines gone, e.g. {lost[0][:90]!r})')
    # 2026-11-16: run on a child's harness branch, it listed that branch's own edits as rolled back. The check is for a merge
    # of the ship branch; for another branch, a listed line is the branch's change unless the line is newer than the branch's base.
    if bad and git('rev-parse', 'MERGE_HEAD') != git('rev-parse', '-q', '--verify', SHIP_REF):
        print(f'== MERGE CHECK: this merge is not {SHIP}; a listed line may be the branch\'s own edit: compare with `git diff $(git merge-base HEAD MERGE_HEAD) MERGE_HEAD -- <path>`')
    for b in bad:
        print(f'== MERGE CHECK: {b}')
    if bad:
        print('== MERGE CHECK: restore each from HEAD (git checkout HEAD -- <path>) unless the change is wanted; a log file is the union of both sides')
    else:
        print('merge-check: no doc rolled back or deleted')
    return 1 if bad else 0


def check_handoff(if_staged):
    if if_staged and HANDOFF not in git('diff', '--cached', '--name-only', '-z').split('\0'):
        return 0
    staged = subprocess.run(['git', '-C', REPO, 'show', f':{HANDOFF}'], capture_output=True, text=True).stdout
    # A merge that brings the handoff as one side had it isn't a write of it: the stamp's age is that side's
    # (2026-11-07: a merge was refused for the working branch's 12-minute-old stamp). Its claims are still checked.
    sb = git('rev-parse', f':{HANDOFF}')
    merged_as_is = bool(git('rev-parse', '-q', '--verify', 'MERGE_HEAD')) and sb in (git('rev-parse', f'MERGE_HEAD:{HANDOFF}'), git('rev-parse', f'HEAD:{HANDOFF}'))
    block, warn = handoff_truth(staged, committing=not merged_as_is)
    if merged_as_is:  # not a write of it: its claims were checked when written; say what's stale, don't block
        warn, block = warn + block, []
    # The stamp is the clock's (2026-11-07: Tod twice wrote a guessed time): within 10 minutes of now, UTC.
    m = re.search(r'\*\*Last updated:\*\* (\d{4}-\d\d-\d\d) (\d\d):(\d\d) UTC', staged)
    if m and not merged_as_is:
        stamp = calendar.timegm(time.strptime(f'{m[1]} {m[2]}:{m[3]}', '%Y-%m-%d %H:%M'))
        # Ahead of the clock is always a typed guess: 2 minutes.
        if stamp - time.time() > 120 or time.time() - stamp > 600:
            block.append(f'"Last updated" says {m[1]} {m[2]}:{m[3]} UTC, but the clock says {time.strftime("%Y-%m-%d %H:%M", time.gmtime())} UTC: write the time from `date -u`')
    for line in warn:
        print(f'handoff check (warning): {line}', file=sys.stderr)
    for line in block:
        print(f'handoff check: {line}', file=sys.stderr)
    return 1 if block else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--handoff', default=os.path.join(REPO, HANDOFF))
    ap.add_argument('--hours', type=float, default=3)
    ap.add_argument('--idle', type=int, default=600)
    ap.add_argument('--check-handoff', action='store_true', help='pre-commit: check the staged handoff against git; exit 1 on a contradiction')
    ap.add_argument('--if-staged', action='store_true', help='with --check-handoff: nothing to do unless the handoff is staged')
    ap.add_argument('--playbook-hash', action='store_true', help="print the hash for an overview page's footer, and exit")
    ap.add_argument('--merge-check', action='store_true', help='during a merge of the ship branch into the working branch: list docs and briefs the merge rolls back or deletes; exit 1 if any')
    ap.add_argument('--tier', metavar='NAME', help="on a helper's ready line: tier.py on its branch (the lane table's branch and base) against its brief's Tier line, and exit")
    a = ap.parse_args()
    todconfig.warn(CFG, sys.stderr if (a.check_handoff or a.playbook_hash) else sys.stdout)
    if a.merge_check:
        sys.exit(merge_check())
    if a.check_handoff:
        sys.exit(check_handoff(a.if_staged))
    if a.tier:
        try:
            hs = open(a.handoff).read()
        except OSError:
            print(f'no handoff at {a.handoff}'); sys.exit(1)
        t = re.search(r'\n(\| (?:Lane|Child) .*?)\n\n', hs, re.S)
        tier_below(t.group(1) if t else '', only=a.tier)
        sys.exit(0)
    if a.playbook_hash:
        print(playbook_hash())
        sys.exit(0)
    if not os.path.exists(os.path.join(REPO, todconfig.NAME)):
        print(f'== no {todconfig.NAME} at {REPO}: every value is a default (python3 {CFG.inst("tools/harness/todconfig.py")} prints them)')
    hooks = git('config', '--get', 'core.hooksPath')
    tod_itself = not CFG.install and not os.path.exists(os.path.join(REPO, todconfig.NAME)) and os.path.exists(os.path.join(REPO, 'tools', 'adopt.py'))
    if tod_itself:
        pass   # a clone of Tod itself installs no hook (CONTRIBUTING.md): nothing there to guard
    elif hooks.rstrip('/') != CFG.inst('tools/hooks') and os.path.realpath(os.path.join(REPO, hooks or '.git/hooks')) != os.path.realpath(os.path.join(REPO, CFG.inst('tools/hooks'))):
        try:
            with open(os.path.join(REPO, git('rev-parse', '--git-path', 'hooks') if not hooks else hooks, 'pre-commit'), encoding='utf-8', errors='replace') as f:
                called = CFG.inst('tools/hooks/pre-commit') in f.read()
        except OSError:
            called = False
        if not called:
            print(f'== HOOK NOT INSTALLED in this checkout: git config core.hooksPath {CFG.inst("tools/hooks")} (per clone and worktree), '
                  f'or call {CFG.inst("tools/hooks/pre-commit")} from your own pre-commit hook; until then nothing checks the handoff or the change log at commit')
    boot()
    agents(a.hours, a.idle)
    jobs()
    handoff(a.handoff)
    questions()
    app_ahead()
    harness()
    stranded()
    live_now()
    roadmap_reflow()
    roadmap_stuck()
    tripwire()
    overview()
    quiet()
    print('== before ending the turn')
    print('  1. Anything ready to merge or ship? 2. A lane free and a ready item whose prerequisites are met? Start it.')
    print('  3. A stall or overtime? Stop it and re-brief. 4. Owner questions? Ask them together; other lanes go on.')
    print('  5. Handoff rewritten (not patched) and its checks silent, one status line with costs sent? Each number in it from a helper\'s message before its report (no reviewer yet) marked unchecked? 6. Something will wake Tod (a job, a child check, the heartbeat, or on a quiet hour the owner, with the heartbeat paused)?')
    print('  7. Lessons since the last check (a mistake, a failed command or deploy, a surprise, an owner correction)? Class-sweep each\n     (every place it can hide, checked and fixed now), then it becomes a')
    print('     rule, template or script change now, with a dated retro line. Prefer a mechanism (script, test, check) to a sentence.')
