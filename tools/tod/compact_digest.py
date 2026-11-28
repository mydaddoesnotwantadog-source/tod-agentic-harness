#!/usr/bin/env python3
"""Tod's compaction tool: nothing Tod knows is lost to a compaction.

Tod runs it by hand:
  compact_digest.py msg    prints the /compact message: the prompt and the live state, one plain paragraph.
  compact_digest.py after  run as the first step after a compaction.
The hook modes below work too, if the owner installs it as Claude Code hooks (a session can't install its own):

  compact_digest.py pre    PreCompact (auto and manual). Its stdout becomes the summary's instructions: the compaction
                           prompt (templates/compact-prompt.md, between its prompt markers), plus the live state the
                           summary must carry (background tasks still running, uncommitted files, how old the handoff is).
  compact_digest.py post   PostCompact. Logs the compaction and keeps the summary it wrote (<scratch>/compactions/, not
                           committed).
  compact_digest.py after  SessionStart, matcher "compact". Its stdout is added to the context right after the summary:
                           the git state, the handoff's freshness and its top sections, and what happened since the
                           handoff was committed, read from the session's own transcript (owner messages verbatim,
                           messages received, actions with side effects, background tasks with no done notice).

Claude Code caps each hook's added text at 10,000 characters, so every output here stays under BUDGET. A hook never
blocks a compaction (blocking one can run the session into the context limit) and never fails the session: any error
prints one line and exits 0.

The coordinating session only (the owner's rule, 2026-11-08): Tod is the session whose id is in the session file
(config `session_file`; the working branch when the file is missing; TOD_ROLE=tod|child overrides). In a child session
every mode does nothing. Paths come from tod.config.json; run it from the repository's top level.
"""
import contextlib, io, json, os, re, subprocess, sys, datetime as dt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'harness'))
import todconfig

CFG = todconfig.load(todconfig.find_repo(os.getcwd()) if not os.environ.get('TOD_REPO') else None)
os.chdir(CFG.repo)
HANDOFF = CFG['handoff']
PROMPT = CFG.inst('templates/compact-prompt.md')
LOG = CFG['scratch'].rstrip('/') + '/compactions.log'
KEEP = CFG['scratch'].rstrip('/') + '/compactions'
TOD_BRANCHES = (CFG['working_branch'],)
TOD_SESSION_FILE = CFG.rel('session_file')
BUDGET = 9500
OWNER_CUT = 500

def git(*a):
    try:
        return subprocess.run(['git', *a], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ''


def now():
    return dt.datetime.now(dt.timezone.utc)


def parse_ts(s):
    try:
        return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except Exception:
        return None


def short(v, n=140):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    s = ' '.join(s.split())
    return s if len(s) <= n else s[:n] + '…'


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(x.get('text', '') for x in content if isinstance(x, dict) and x.get('type') == 'text')
    return ''


SYSTEM_STARTS = ('<task-notification>', 'This session is being continued', 'Stop hook feedback',
                 '<local-command', '<command-', '[Request interrupted', "This session's worker process",
                 '# Workflow authoring', 'Caveat:', '[SYSTEM NOTIFICATION', 'Base directory for this skill',
                 '<agent-message')


def owner_text(t):
    t = re.sub(r'(?s)<system-reminder>.*?</system-reminder>', '', t).strip()
    return '' if (not t or t.startswith(SYSTEM_STARTS)) else t


SIDE = {
    'mcp__claude-code-remote__send_message': ('message sent', ('session_id', 'message')),
    'mcp__claude-code-remote__create_session': ('session created', ('title',)),
    'mcp__claude-code-remote__archive_session': ('session archived', ('session_id',)),
    'mcp__claude-code-remote__interrupt_session': ('session interrupted', ('session_id',)),
    'mcp__claude-code-remote__create_trigger': ('scheduled task created', ('name', 'cron_expression', 'run_once_at')),
    'mcp__claude-code-remote__update_trigger': ('scheduled task changed', ('trigger_id', 'enabled', 'cron_expression')),
    'mcp__claude-code-remote__delete_trigger': ('scheduled task deleted', ('trigger_id',)),
    'mcp__claude-code-remote__send_later': ('wake-up scheduled', ('delay_minutes', 'at')),
    'mcp__claude-code-remote__fire_trigger': ('scheduled task fired', ('trigger_id',)),
    'Artifact': ('artifact', ('action', 'url', 'file_path')),
    'AskUserQuestion': ('question asked', ('questions',)),
}


def record(path, since):
    """What happened in the transcript after `since` (all of it when since is None)."""
    r = dict(owner=[], received=[], actions=[], started={}, done=set())
    names = {}
    try:
        fh = open(path, encoding='utf-8', errors='replace')
    except Exception:
        return r
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get('isSidechain'):
                continue
            ts = parse_ts(d.get('timestamp', ''))
            if not ts or (since and ts <= since):
                continue
            hm = ts.strftime('%H:%M')
            content = (d.get('message') or {}).get('content')
            att = d.get('attachment') if isinstance(d.get('attachment'), dict) else {}
            queued = att.get('prompt') if att.get('type') == 'queued_command' else None
            if d.get('type') == 'user' or isinstance(queued, str):
                t = queued if isinstance(queued, str) else text_of(content)
                m = re.match(r'<agent-message from="(\w+)"', t)
                if m:
                    r['done'].add(m.group(1))
                    r['received'].append(f'{hm} subagent report: ' + short(re.sub(r'<[^>]+>', ' ', t), 200))
                for m in re.finditer(r'<task-id>([^<]+)</task-id>', t):
                    if re.search(r'<status>(completed|failed|stopped|killed)</status>', t):
                        r['done'].add(m.group(1).strip())
                o = owner_text(t)
                if o:
                    r['owner'].append(f'{hm} owner: ' + short(o, OWNER_CUT))
            if not isinstance(content, list):
                continue
            for x in content:
                if not isinstance(x, dict):
                    continue
                if x.get('type') == 'tool_use':
                    n, inp = x.get('name', ''), x.get('input') or {}
                    names[x.get('id')] = (n, hm, inp)
                    if n in SIDE:
                        label, keys = SIDE[n]
                        r['actions'].append(f'{hm} {label}: ' + ', '.join(
                            f'{k}={short(inp[k], 90)}' for k in keys if k in inp))
                    elif n == 'Bash' and re.search(r'git (push|commit)|hlog\.py begin|' + (re.escape(CFG['commands'].get('ship') or '') or r'\bship\b'),
                                                   inp.get('command', '')):
                        r['actions'].append(f'{hm} shell: ' + short(inp['command'], 150))
                elif x.get('type') == 'tool_result':
                    n, hm0, inp = names.get(x.get('tool_use_id'), ('', '', {}))
                    body = x.get('content')
                    t = body if isinstance(body, str) else text_of(body)
                    if n == 'ReadNotifications':
                        t2 = re.sub(r'(?s)^\[SYSTEM NOTIFICATION.*?oldest first\.[^\n]*\n', '', t)
                        if t2.strip() and 'Exactly 0' not in t[:400]:
                            r['received'].append(f'{hm0} received: ' + short(t2, 280))
                    elif n in ('Workflow', 'Agent') or (n == 'Bash' and inp.get('run_in_background')):
                        m = re.search(r'Task ID: (\w+)|agentId: (\w+)|with ID: (\w+)', t)
                        if m:
                            tid = next(g for g in m.groups() if g)
                            mm = re.search(r"name: '([^']+)'", inp.get('script', ''))
                            what = mm.group(1) if mm else (inp.get('description') or inp.get('command', ''))
                            r['started'][tid] = f'{hm0} {n}: ' + short(what, 90)
    return r


def take(lines, budget):
    out, used = [], 0
    for l in lines:
        if used + len(l) + 1 > budget:
            out.append(f'  … {len(lines) - len(out)} more cut to fit')
            break
        out.append(l)
        used += len(l) + 1
    return out


def role():
    """(branch, is_tod). Tod is the session named in TOD_SESSION_FILE; the branch is the fallback."""
    branch = git('rev-parse', '--abbrev-ref', 'HEAD')
    r = os.environ.get('TOD_ROLE')
    if r in ('tod', 'child'):
        return branch, r == 'tod'
    me = os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', '').replace('cse_', 'session_')
    try:
        with open(TOD_SESSION_FILE, encoding='utf-8') as f:
            tod = f.read().split()[0].replace('cse_', 'session_')
    except Exception:
        tod = ''
    if me and tod:
        return branch, me == tod
    return branch, branch in TOD_BRANCHES


def handoff_since():
    h = git('log', '-1', '--format=%H|%cI|%s', '--', HANDOFF)
    if not h:
        return None, '', ''
    hh, hts, hs = h.split('|', 2)
    return parse_ts(hts), hh, hs


def running(r):
    return [v + f' [id {k}]' for k, v in r['started'].items() if k not in r['done']]


def state_line(branch):
    dirty = [l[3:] for l in git('status', '--porcelain').splitlines() if l.strip()]
    return (f'Now {now():%Y-%m-%d %H:%M} UTC. Branch {branch}, head {git("log", "-1", "--format=%h %s")[:90]}. '
            f'Uncommitted: {len(dirty)}' + (' (' + ', '.join(dirty[:8]) + ')' if dirty else '') + '.')


def cmd_pre(hook):
    branch, tod = role()
    tpath = hook.get('transcript_path') or ''
    out = []
    if tod:
        try:
            with open(PROMPT, encoding='utf-8') as f:
                p = f.read()
            m = re.search(r'(?s)<!-- prompt -->(.*?)<!-- /prompt -->', p)
            out.append((m.group(1) if m else p).strip())
        except Exception:
            out.append(f'Summarize as Tod. The live state is in {HANDOFF}; keep every live track with '
                       'exact ids, every open owner item, the owner\'s decisions word for word, and end with a '
                       'numbered list of next actions.')
        since, hh, _ = handoff_since()
        out.append('\nLive state at this compaction (from the hook; carry it into the summary):')
        out.append(state_line(branch))
        if since:
            out.append(f'The handoff was last committed at {hh[:7]}, '
                       f'{int((now() - since).total_seconds() // 60)} minutes ago.')
        r = record(tpath, since) if tpath else None
        if r and running(r):
            out.append('Background tasks started with no done notice yet (each will report; its result is work to do):')
            out += ['  ' + l for l in running(r)]
        if r and r['owner']:
            out.append('The owner\'s messages since the handoff (keep their words exactly):')
            out += take(['  ' + l for l in r['owner']], 3500)
    text = '\n'.join(out)
    print(text[:BUDGET])
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'a') as f:
            f.write(f'{now():%Y-%m-%d %H:%M} pre {hook.get("trigger", "?")} role={"tod" if tod else "child"} '
                    f'instructions={len(text)} chars\n')
    except Exception:
        pass


def cmd_post(hook):
    s = hook.get('compact_summary') or ''
    stamp = f'{now():%Y%m%d-%H%M%S}'
    try:
        os.makedirs(KEEP, exist_ok=True)
        with open(os.path.join(KEEP, stamp + '.md'), 'w') as f:
            f.write(s)
        with open(LOG, 'a') as f:
            f.write(f'{now():%Y-%m-%d %H:%M} post {hook.get("trigger", "?")} summary={len(s)} chars, '
                    f'names the handoff: {"yes" if "HANDOFF" in s else "NO"}, kept {KEEP}/{stamp}.md\n')
    except Exception:
        pass


def section(text, title, limit):
    m = re.search(r'(?ms)^## ' + re.escape(title) + r'.*?(?=^## |\Z)', text)
    return (m.group(0).strip()[:limit] + ('…' if m and len(m.group(0)) > limit else '')) if m else ''


def cmd_after(hook):
    branch, tod = role()
    tpath = hook.get('transcript_path') or ''
    head = ['AFTER COMPACTION (compact_digest.py after). Read this before anything else.',
            state_line(branch)]
    since = None
    if tod:
        since, hh, hs = handoff_since()
        if since:
            after = git('log', '--oneline', f'{hh}..HEAD').splitlines()
            head.append(f'Handoff last committed {int((now() - since).total_seconds() // 60)} min ago at {hh[:7]} '
                        f'("{short(hs, 80)}"); {len(after)} commits since' + (': ' + '; '.join(after[:6]) if after else '.'))
        # The quiet pause (the owner's rule, 2026-11-20): a compaction is a wake, so a paused heartbeat goes back on first.
        try:
            hf = open(HANDOFF, encoding='utf-8', errors='replace').read()
        except OSError:
            hf = ''
        if re.search(r'^\s*[-*]?\s*Heartbeat paused since', hf, re.M):
            tid = re.search(r'Heartbeat `([^`\s]+)`', hf)
            head.append('HEARTBEAT PAUSED (the quiet pause): turn it back on now (update_trigger '
                        + (tid.group(1) if tid else 'the id in the handoff\'s "This machine"') + ', enabled true), then drop the handoff\'s line.')
    r = record(tpath, since) if tpath else dict(owner=[], received=[], actions=[], started={}, done=set())
    def tail(title, lines, budget):
        """The newest lines that fit the budget, in time order, with a count of what was left out."""
        keep, used = [], 0
        for l in reversed(lines):
            if used + len(l) + 3 > budget:
                break
            keep.insert(0, '  ' + l)
            used += len(l) + 3
        if not keep:
            return []
        cut = len(lines) - len(keep)
        return [title + (f' (the newest {len(keep)}; {cut} older left out)' if cut else '')] + keep
    rec = (tail('Background tasks started with no done notice seen (running, or the result is unread):', running(r), 1500)
           + tail('Owner messages (verbatim, cut at 500 characters):', r['owner'], 2600)
           + tail('Received:', r['received'], 1200)
           + tail('Actions with side effects:', r['actions'], 1500))
    label = 'Since the handoff was committed' if tod else 'This session\'s record'
    rec = [f'{label} (from the transcript):'] + (rec or ['  nothing recorded.'])
    tod_md = CFG['tod_md'] if os.path.exists(CFG['tod_md']) else CFG.inst('templates/TOD.md')
    foot = ([f'Next: read {tod_md} (the coordinator\'s rules), then {HANDOFF} in full, rewrite it first if anything above is newer than it '
             '(playbook §4), then carry on with its next action.'] if tod else
            ['Next: re-read your brief, then carry on with your next action.'])
    used = sum(len(l) + 1 for l in head + foot)
    rec = take(rec, BUDGET - used - 900)
    used += sum(len(l) + 1 for l in rec)
    excerpt = []
    if tod and os.path.exists(HANDOFF):
        with open(HANDOFF, encoding='utf-8', errors='replace') as f:
            h = f.read()
        room = BUDGET - used - 200
        if room > 400:
            parts = [section(h, 'Live', room // 3), section(h, 'Children', room // 3), section(h, 'Ready to start', room // 3)]  # templates/HANDOFF.md's sections
            excerpt = ['===== handoff excerpt (the full file is on disk) ====='] + [p for p in parts if p]
            ex = '\n'.join(excerpt)[:room]
            excerpt = [ex, '===== end of excerpt =====']
    print('\n'.join(head + excerpt + rec + foot)[:BUDGET])


def own_transcript():
    sid = os.environ.get('CLAUDE_CODE_SESSION_ID', '')
    proj = os.getcwd().replace('/', '-')
    p = os.path.expanduser(f'~/.claude/projects/{proj}/{sid}.jsonl')
    return p if sid and os.path.exists(p) else ''


def cmd_msg(hook):
    """The /compact message: one plain paragraph (the compose box rejected slashes at word starts,
    backticks and list markers on 2026-11-06), the prompt plus the live state."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_pre(hook)
    t = buf.getvalue()
    t = re.sub(r'`', '', t)
    t = re.sub(r'(?m)^\s*(\d+\.|-)\s+', '', t)
    t = re.sub(r'(?<![\w.])/(?=\w)', '', t)  # no word starts with a slash
    t = ' '.join(t.split())
    print('/compact ' + t[:6000])


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    if mode in ('', '-h', '--help'):
        print(__doc__)
        return
    hook = {}
    if not sys.stdin.isatty():
        try:
            hook = json.load(sys.stdin)
        except Exception:
            hook = {}
    hook.setdefault('transcript_path', own_transcript())
    if not role()[1]:
        return  # a child session: unchanged (the coordinating session only)
    {'pre': cmd_pre, 'post': cmd_post, 'after': cmd_after, 'msg': cmd_msg}.get(mode, lambda h: print(f'unknown mode {mode!r}'))(hook)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f'compact_digest.py {" ".join(sys.argv[1:])} failed: {e}. Read the handoff by hand.')
    sys.exit(0)
