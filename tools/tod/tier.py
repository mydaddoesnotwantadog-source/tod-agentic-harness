#!/usr/bin/env python3
"""A diff's verification triggers and tier (CLAUDE.md, Verification tiers). Python 3 standard library only.

    python3 tools/tod/tier.py <base> [<head>] [--json] [--repo DIR]

What counts as an app file, a layout file, the settings file, the switch registry, the tests and the rigs comes from
tod.config.json in the repository (`app_files` and `tier`; docs/config.md). The code heuristics below (functions, tables,
CSS rules, DOM controls) read JavaScript, HTML and CSS; another stack still gets the path-level triggers.

Prints each trigger that fires (reach, layout, what's drawn, tests, switch) with the lines or names that fired it, every
lead a trigger needs judgement on (a lead is never a fire, and never silence), the fast-path shape the diff could be, then
`tier: full: <triggers>`, `tier: standard`, `tier: fast <shape> (candidate: ...)` or `tier: none (...)`. Tod names a fast
shape, so a fast tier is always printed as a candidate. 2026-11-19 (the owner's audit: no rule held on a sentence alone).
"""
import argparse, json, os, re, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'harness'))
import todconfig

# Set from tod.config.json by configure(); the values here are the config's defaults.
APP = ['src/']
CODE = ['src/']          # where call sites, classes and constants are looked up
RIG = []
TESTS, E2E = 'tests/', 'tests/e2e'
STAMP_FILE, STAMP = None, None
REGISTRY = None
WORKING_REF = 'origin/main'
CONFIG_FILE = None
SWITCH_MARK = re.compile(r'\(switch [A-Z]')
LAYOUT_FILES, LAYOUT_EXEMPT, MARKUP = [], [], []
FMT = 'fmt'
DRIVE = None


def configure(cfg):
    global APP, CODE, RIG, TESTS, E2E, STAMP_FILE, STAMP, REGISTRY, WORKING_REF, CONFIG_FILE, SWITCH_MARK, LAYOUT_FILES, LAYOUT_EXEMPT, MARKUP, FMT, DRIVE
    t = cfg['tier']
    APP, CODE, RIG = list(cfg['app_files']), list(t['code'] or cfg['app_files']), list(t['rig'] or [])
    TESTS, E2E = t['tests'] or 'tests/', t['e2e'] or 'tests/e2e'
    st = t.get('stamp') or {}
    STAMP_FILE, STAMP = (st.get('file'), re.compile(st['line'])) if st.get('file') and st.get('line') else (None, None)
    REGISTRY, CONFIG_FILE = t['registry'], t['config_file']
    WORKING_REF = cfg.ref('working_branch')
    SWITCH_MARK = re.compile(t['switch_marker']) if t['switch_marker'] else None
    LAYOUT_FILES, LAYOUT_EXEMPT, MARKUP = list(t['layout_files'] or []), list(t['layout_exempt'] or []), list(t['markup'] or [])
    FMT = t['formatter_prefix'] or ''
    DRIVE = re.compile(t['main_screen'], re.I) if t['main_screen'] else None


def is_app(p):
    return todconfig.match(p, APP) and not p.startswith(TESTS)


def is_marked_switch(t):
    return bool(SWITCH_MARK and SWITCH_MARK.search(t))

LAYOUT_JS = re.compile(r'\b(measure\w*|resize\w*|ResizeObserver|orientation\w*|getBoundingClientRect|innerWidth|innerHeight|'
                       r'(?:offset|client|scroll)(?:Width|Height)|getComputedStyle|fit\w*|shrink\w*|setLines\w*)\b|\.style\.', re.I)
DRAWN = re.compile(r'(?:^|[{;])\s*(color|background(-color)?|opacity|font-size|font-weight|font|line-height|letter-spacing|fill)\s*:', re.I)
SIZE = re.compile(r'(?:^|[{;])\s*((min-|max-)?(width|height)|padding[\w-]*|margin[\w-]*|gap|font-size|inset|flex-basis)\s*:', re.I)
JS_DRAWN = re.compile(r'\.style\.(color|background\w*|fill|font\w*|opacity|lineHeight|letterSpacing)\s*=(?!=)|\.(fillStyle|strokeStyle|font)\s*=(?!=)|'
                      r'setProperty\(\s*[\'"`](color|background(-color)?|fill|font(-size|-weight)?|opacity|--[\w-]+)[\'"`]')
CONTROL_SEL = re.compile(r'button|btn|input|select|\[role|toggle|chip', re.I)
CONTROL_ADD = re.compile(r'<(button|input|select)\b|role=["\'](button|switch|checkbox|tab|slider)|createElement\([\'"](button|input|select)|class(Name)?\s*=\s*["\'][^"\']*\b(btn|toggle|chip)', re.I)
E2E_WAIT = re.compile(r'\b(waitFor\w*|setTimeout|timeout|sleep|delay)\b', re.I)
GUARD = re.compile(r'\breturn\b|\bif\s*\(|\bthrow\b|\bcatch\b|\?\?|\?\.|\bbreak\b|\bcontinue\b|\bMath\.(min|max)\b|\bclamp')
JS_BUILTIN = {'length', 'some', 'every', 'map', 'filter', 'find', 'bind', 'call', 'apply', 'push', 'slice', 'forEach', 'includes',
              'indexOf', 'keys', 'values', 'entries', 'get', 'set', 'has'}
TABLE_KEY = re.compile(r'(?:^|[{,])\s*([\'"]?)(\w+)\1\s*:')


def table_keys(t):
    """The keys of an object-literal line, quoted ones too ('tightAll': x), never words inside a string or comment
    (2026-11-19: code_mask blanks a quoted key, so the keys are read from t where the mask keeps the delimiter
    and the colon)."""
    m = code_mask(t)
    u = re.sub(r'/\*.*?\*/', lambda c: ' ' * len(c.group()), t)  # a block comment before a key is space (tripwire, 2026-11-19)
    return [k.group(2) for k in TABLE_KEY.finditer(u) if m[k.end() - 1] == ':' and m[k.start()] == u[k.start()]]
NOT_FN = {'if', 'for', 'while', 'switch', 'catch', 'function', 'return', 'with', 'else', 'do', 'try', 'constructor', 'super'}
DEFS = [re.compile(p) for p in (
    r'\bfunction\s*\*?\s*(\w+)\s*\(',
    r'\b(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|\w+\s*=>)',
    r'(?:^|[,{]\s*)(\w+)\s*:\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|\w+\s*=>)',
    r'[.\w]\.(\w+)\s*=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|\w+\s*=>)',
    r'^\s*(?:static\s+|async\s+|get\s+|set\s+)*(\w+)\s*\([^;]*\)\s*\{')]


class Repo:
    def __init__(self, d):
        self.d, self.cache, self.fns = d, {}, {}

    def git(self, *a):
        r = subprocess.run(['git', '-C', self.d, *a], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else ''

    def show(self, ref, path):
        k = (ref, path)
        if k not in self.cache:
            self.cache[k] = self.git('show', f'{ref}:{path}')
        return self.cache[k]

    def ranges(self, ref, path):
        """Every function in a file: (start line, end line, name), lines 1-based."""
        k = (ref, path)
        if k not in self.fns:
            self.fns[k] = fn_ranges(self.show(ref, path)) if path.endswith(('.js', '.mjs', '.cjs', '.html')) else []
        return self.fns[k]

    def masked(self, ref, path):
        k = ('mask', ref, path)
        if k not in self.cache:
            self.cache[k] = code_mask(self.show(ref, path)).split('\n')
        return self.cache[k]

    def enclosing(self, ref, path, line):
        inside = [r for r in self.ranges(ref, path) if r[0] <= line <= r[1]]
        return min(inside, key=lambda r: r[1] - r[0])[2] if inside else None


def code_mask(src):
    """src with comments and string contents blanked (same length), so braces and names in them don't count."""
    out, i, n = list(src), 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith('//', i):
            j = src.find('\n', i); j = n if j < 0 else j
            for k in range(i, j): out[k] = ' '
            i = j
        elif src.startswith('/*', i):
            j = src.find('*/', i + 2); j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != '\n': out[k] = ' '
            i = j
        elif c in '\'"`':
            j = i + 1
            while j < n and src[j] != c and (c == '`' or src[j] != '\n'):
                j += 2 if src[j] == '\\' else 1
            for k in range(i + 1, min(j, n)):
                if out[k] != '\n': out[k] = ' '
            i = j + 1
        else:
            i += 1
    return ''.join(out)


def fn_ranges(src):
    m = code_mask(src)
    starts = [0]
    for i, ch in enumerate(m):
        if ch == '\n': starts.append(i + 1)
    lines, out = m.split('\n'), []
    for ln, text in enumerate(lines, 1):
        for rx in DEFS:
            d = rx.search(text)
            if not d or d.group(1) in NOT_FN:
                continue
            pos = m.find('{', starts[ln - 1] + d.end(1))
            nl = m.find('\n', starts[ln - 1] + d.end(1))
            if pos < 0 or ('=>' in text and nl >= 0 and pos > nl and not text.rstrip().endswith(('{', '=>', '('))):
                out.append((ln, ln, d.group(1))); break
            depth, j = 0, pos
            while j < len(m):
                if m[j] == '{': depth += 1
                elif m[j] == '}':
                    depth -= 1
                    if depth == 0: break
                j += 1
            out.append((ln, m.count('\n', 0, j) + 1, d.group(1)))
            break
    return out


def parse_diff(text):
    """{path: {'add': [(new line, text)], 'del': [(old line, text)]}} from `git diff -U0`."""
    files, cur, o, n, old = {}, None, 0, 0, None
    for line in text.splitlines():
        if line.startswith('diff --git'):
            cur = None
        elif line.startswith('+++ '):
            p = line[4:]
            cur = files.setdefault(p[2:] if p != '/dev/null' else old, {'add': [], 'del': []})
        elif line.startswith('--- '):
            old = line[6:] if line.startswith('--- a/') else None
        elif line.startswith('@@'):
            h = re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)', line)
            o, n = int(h.group(1)), int(h.group(2))
        elif cur is not None and line.startswith('+'):
            cur['add'].append((n, line[1:])); n += 1
        elif cur is not None and line.startswith('-'):
            cur['del'].append((o, line[1:])); o += 1
    for p, f in files.items():
        if STAMP_FILE and p == STAMP_FILE:
            f['add'] = [x for x in f['add'] if not STAMP.match(x[1])]
            f['del'] = [x for x in f['del'] if not STAMP.match(x[1])]
    return {p: f for p, f in files.items() if f['add'] or f['del']}


def css_selectors(src):
    """For each line of a stylesheet, the selector of the rule it sits in ('' at the top)."""
    m, stack, sel, out = code_mask(src), [], '', []
    for line in m.split('\n'):
        out.append(' '.join(stack))
        for part in re.split(r'([{}])', line):
            if part == '{': stack.append(sel.strip()); sel = ''
            elif part == '}': stack and stack.pop(); sel = ''
            else: sel += part
        if ';' in sel: sel = ''
    return out


class Tier:
    def __init__(self, repo, base, head):
        self.r, self.base, self.head = repo, base, head
        self.diff = parse_diff(repo.git('diff', '-U0', '--no-renames', base, head, '--'))
        self.fires, self.leads = {}, []
        reg = (repo.show(head, REGISTRY) or repo.show(WORKING_REF, REGISTRY)) if REGISTRY else ''
        self.reg_fns = set(re.findall(r'\bd\.(_?\w+)\s*=', reg)) - {'cfg'}
        self.reg_cfg = set(re.findall(r'\bd\.cfg\??\.(\w+)', reg))
        # Every key the registry reads or writes under d (d.live.L.tightAll, 'tightAll' in d.live.L, { ...d.live.L, tightAll: x }),
        # so a default flipped in a table outside the settings file (a module's own defaults table) is a switch (2026-11-19).
        chains = [c.split('.') for c in re.findall(r'\bd\.(\w+(?:\??\.\w+)+)', reg.replace('?.', '.'))]
        objs = {x for c in chains for x in c[:-1]}
        # Every key in the braces after a spread, quoted or not ({ ...d.live.L, a: false, 'b': false }).
        spread = [k for body in re.findall(r'\.\.\.d\.[\w.?]+\s*,([^{}]*)\}', reg) for k in table_keys(',' + body)]
        keys = {c[-1] for c in chains} | set(re.findall(r'[\'"](\w+)[\'"]\s+in\s+d\.', reg)) | set(spread)
        self.reg_keys = {k for k in keys - objs - JS_BUILTIN if len(k) >= 3} | self.reg_cfg

    def fire(self, trig, why):
        self.fires.setdefault(trig, []).append(why)

    def app(self):
        return {p: f for p, f in self.diff.items() if is_app(p)}

    def changed_fns(self):
        """{(path, name)} for every app JS function a changed line sits in (new side for adds, old side for deletions)."""
        out = set()
        for p, f in self.app().items():
            if not p.endswith(('.js', '.mjs', '.html')):
                continue
            for side, ref in (('add', self.head), ('del', self.base)):
                for ln, _ in f[side]:
                    name = self.r.enclosing(ref, p, ln)
                    if name: out.add((p, name))
        return out

    def grep(self, word, fixed=True):
        out = self.r.git('grep', '-n', '-w', *(['-F'] if fixed else []), '-e', word, self.head, '--', *CODE)
        hits = []
        for line in out.splitlines():
            m = re.match(r'[^:]+:([^:]+):(\d+):(.*)', line)
            if m: hits.append((m.group(1), int(m.group(2)), m.group(3)))
        return hits

    def class_files(self, c):
        """Files whose markup or code uses class c as a class: class="...", classList calls, className, a selector string."""
        e = re.escape(c)
        ctx = re.compile(r'class(?:Name)?\s*\+?=\s*["\'`{][^"\'`]*(?<![\w-])%s(?![\w-])|classList\.\w+\([^)]*["\'`]%s["\'`]|'
                         r'["\'`][\w\s#.>:\[\]=-]*\.%s(?![\w-])[\w\s#.>:\[\],=()-]*["\'`]' % (e, e, e))
        return sorted({f for f, _, t in self.grep(c) if f.endswith(('.js', '.mjs', '.html')) and ctx.search(t)})

    def callers(self, name, home):
        """name's call sites and by-reference uses, as [(file, enclosing function or '<module>')]: (certain, vague). When
        more than one file defines the name (a method several classes have), only home's own uses are certain."""
        out, defs = [], {}
        for p, ln, text in self.grep(name):
            if not p.endswith(('.js', '.mjs')):
                continue
            t = self.r.masked(self.head, p)[ln - 1] if p.endswith(('.js', '.mjs')) else code_mask(text)
            if not re.search(r'\b%s\b' % re.escape(name), t):
                continue
            if any((d := rx.search(t)) and d.group(1) == name for rx in DEFS):
                defs[p] = defs.get(p, 0) + 1; continue
            if not re.search(r'\bimport\b|\bexport\s*\{', t):
                out.append((p, self.r.enclosing(self.head, p, ln) or '<module>'))
        if sum(defs.values()) <= 1:
            return out, []
        if defs.get(home) == 1:
            return [c for c in out if c[0] == home], [c for c in out if c[0] != home]
        return [], out

    def reach(self):
        for p, name in sorted(self.changed_fns()):
            if len(name) < 3:
                continue
            cs, vague = self.callers(name, p)
            vfiles = sorted({f for f, _ in vague})
            if vfiles:
                self.leads.append(f'reach: {name} ({p}): other files define the name too; uses by that name in '
                                  f'{", ".join(vfiles[:8])}{" …" if len(vfiles) > 8 else ""}: check which call this one')
            self.walk(name, p, cs)
            self.classes_of(p, name)
        self.css_reach()
        self.const_reach()
        self.top_reach()

    def top_reach(self):
        """A changed top-level const/let/var (exported or not; not a function, which reach() follows): its uses, walked up
        to their entry points as for a function (2026-11-19: a changed scalar outside any function was dropped)."""
        for p, f in self.app().items():
            if not p.endswith(('.js', '.mjs')):
                continue
            done = set()
            for side, ref in (('add', self.head), ('del', self.base)):
                fns = {(a, n) for a, _, n in self.r.ranges(ref, p)}
                for start, end, name in top_decls(self.r.show(ref, p)):
                    if name in done or len(name) < 3 or (start, name) in fns or not any(
                            start <= ln <= end and not self.r.enclosing(ref, p, ln) for ln, _ in f[side]):  # a line in a function: reach() has it
                        continue
                    done.add(name)
                    uses = []
                    for fp, ln, _ in self.grep(name):
                        if not fp.endswith(('.js', '.mjs')) or fp == p and start <= ln <= end:
                            continue
                        t = self.r.masked(self.head, fp)[ln - 1]
                        if re.search(r'\b%s\b' % re.escape(name), t) and not re.search(r'\bimport\b|\bexport\s*\{', t):
                            uses.append((fp, self.r.enclosing(self.head, fp, ln) or '<module>'))
                    self.walk(name, p, sorted(set(uses)))

    def walk(self, name, p, cs):
        """Up name's uses cs to their entry points; fires reach when there are more than one."""
        seen, frontier, entries, cut = set(cs), list(cs), set(), set()
        for depth in range(3):  # up the callers to their entry points
            nxt = []
            for fp, fn in frontier:
                up, v = self.callers(fn, fp) if fn != '<module>' else ([], [])
                if v: cut.add(fn)
                if not up or depth == 2:
                    entries.add((fp, fn)); continue
                for c in up:
                    if c not in seen and c[1] != name:
                        seen.add(c); nxt.append(c)
            frontier = nxt
        entries.update(frontier)
        if len(entries) > 1:
            mods = {}
            for f, n in sorted(entries): mods.setdefault(f, []).append(n)
            where = '; '.join(f'{f} ({", ".join(ns[:4])}{" …" if len(ns) > 4 else ""})' for f, ns in list(mods.items())[:10])
            self.fire('reach', f'{name} ({p}) reaches {len(entries)} entry points in {len(mods)} files: {where}'
                      + (f' [callers of {", ".join(sorted(cut)[:4])} in other files are leads: the name is defined twice]' if cut else ''))

    def classes_of(self, p, name):
        """A changed function's CSS classes: used by more than one file's markup or code (2026-11-18: a fit function had one caller,
        but its .fit class and a container rule took the change to another screen)."""
        src = self.r.show(self.head, p).split('\n')
        rng = [r for r in self.r.ranges(self.head, p) if r[2] == name]
        if not rng:
            return
        body = '\n'.join(src[rng[0][0] - 1:rng[0][1]])
        names = set(re.findall(r'classList\.(?:add|remove|toggle|contains)\(\s*[\'"]([\w-]+)', body))
        for s in re.findall(r'className\s*\+?=\s*[\'"`]([^\'"`$]+)', body):
            names.update(s.split())
        for c in sorted(names):
            files = self.class_files(c)
            if len(files) > 1:
                self.fire('reach', f'{name} ({p}) sets .{c}, used by {", ".join(files)}')

    def css_reach(self):
        for p, f in self.diff.items():
            if not (p.endswith('.css') and is_app(p)) and p not in MARKUP:
                continue
            names = set()
            for side, ref in (('add', self.head), ('del', self.base)):
                sels = css_selectors(self.r.show(ref, p))
                for ln, text in f[side]:
                    s = (sels[ln - 1] if ln - 1 < len(sels) else '') + ' ' + text
                    if p in MARKUP and '{' not in s:
                        continue
                    names.update('.' + c for c in re.findall(r'\.([a-zA-Z][\w-]*)', s))
                    names.update(re.findall(r'(--[\w-]+)', s))
            for n in sorted(names):
                files = self.class_files(n[1:]) if n.startswith('.') else sorted({x for x, _, _ in self.grep(n)})
                if len(files) > 1:
                    self.fire('reach', f'{p}: {n} used by {", ".join(files[:8])}{" …" if len(files) > 8 else ""}')

    def const_reach(self):
        for p, f in self.app().items():
            if not p.endswith(('.js', '.mjs')):
                continue
            for side, ref in (('add', self.head), ('del', self.base)):
                src = self.r.show(ref, p)
                for m in re.finditer(r'^export\s+(?:const|let|var)\s+(\w+)\s*=\s*[{\[]', src, re.M):
                    start = src.count('\n', 0, m.start()) + 1
                    end = next((r[1] for r in fn_ranges_of_table(src, m)), start)
                    for ln, text in f[side]:
                        if start <= ln <= end:
                            key = re.match(r'\s*[\'"]?(\w+)[\'"]?\s*:', text)
                            word = key.group(1) if key and ln != start else m.group(1)
                            files = sorted({x for x, _, _ in self.grep(word)} - {p})
                            if len(files) > 1:
                                self.fire('reach', f'{p}: {m.group(1)}{"." + word if word != m.group(1) else ""} used by {", ".join(files[:8])}{" …" if len(files) > 8 else ""}')

    def layout_drawn(self):
        layout_drive = False
        for p, f in self.app().items():
            lines = [('+', t) for _, t in f['add']] + [('-', t) for _, t in f['del']]
            if todconfig.match(p, LAYOUT_FILES):
                self.fire('layout', f'{p} ({len(lines)} lines)')
                layout_drive |= bool(DRIVE) and (bool(DRIVE.search(p)) or p.endswith('.css') and any(DRIVE.search(t) for _, t in lines))
            if p.endswith(('.js', '.mjs', '.html')):
                for s, t in lines:
                    if LAYOUT_JS.search(re.sub(r'(^|\s)//.*$', '', t)) and not todconfig.match(p, LAYOUT_EXEMPT):
                        self.fire('layout', f'{p}: {s} {t.strip()[:100]}')
                        layout_drive |= bool(DRIVE and DRIVE.search(p))
                    if JS_DRAWN.search(re.sub(r'(^|\s)//.*$', '', t)) and p.endswith(('.js', '.mjs')):
                        self.fire("what's drawn", f'{p}: {s} {t.strip()[:100]} (set from JS)')
                    if s == '+' and CONTROL_ADD.search(t):
                        self.fire("what's drawn", f'{p}: control added: {t.strip()[:100]}')
            if p.endswith('.css') or p in MARKUP:
                for side, ref, sign in (('add', self.head, '+'), ('del', self.base, '-')):
                    sels = css_selectors(self.r.show(ref, p))
                    for ln, t in f[side]:
                        sel = sels[ln - 1] if ln - 1 < len(sels) else ''
                        if '{' in t:  # a one-line rule (`.a { color: x; }`): its own selector
                            sel = (sel + ' ' + code_mask(t)[:t.rfind('{')].split('}')[-1]).strip()
                        if p in MARKUP and not sel:
                            continue
                        if DRAWN.search(t):
                            self.fire("what's drawn", f'{p}: {sign} {t.strip()[:80]} in {sel[:60] or "(top)"}')
                        elif SIZE.search(t) and CONTROL_SEL.search(sel):
                            self.fire("what's drawn", f'{p}: {sign} {t.strip()[:80]} in a control rule {sel[:60]}')
                        if DRIVE and DRIVE.search(sel): layout_drive = True
        for p, name in self.changed_fns():
            if FMT and name.startswith(FMT):
                self.fire('layout', f'{name} ({p}): a formatter (its text is drawn into a box)')
        if layout_drive and 'layout' in self.fires:
            self.leads.append("what's drawn: layout changes on the main screen (tier.main_screen): is text there newly shown, larger or on more lines?")

    def tests(self):
        for p, f in self.diff.items():
            if not p.startswith(TESTS):
                continue
            if f['add']:
                self.fire('tests', f'{p}: {len(f["add"])} added, {len(f["del"])} deleted')
            elif f['del']:
                self.leads.append(f'tests: {p}: {len(f["del"])} lines deleted only (a removal\'s own test lines?)')
            for ln, t in f['add']:
                if p.startswith(E2E) and E2E_WAIT.search(t):
                    self.fire('tests', f'{p}:{ln}: an e2e wait or timeout: {t.strip()[:90]}')

    def switch(self):
        if REGISTRY and REGISTRY in self.diff:
            self.fire('switch', f'{REGISTRY} changed')
        for p, f in self.app().items():
            for s, ln, t in [('+', ln, t) for ln, t in f['add']] + [('-', ln, t) for ln, t in f['del']]:
                key = re.match(r'\s*(\w+)\s*:', t)
                if p == CONFIG_FILE and (is_marked_switch(t) or key and key.group(1) in self.reg_cfg):
                    self.fire('switch', f'{CONFIG_FILE}: {s} {t.strip()[:100]}')
                elif p != CONFIG_FILE and (ks := self.default_keys(p, s, ln, t)):
                    self.fire('switch', f'{p}: {s} {t.strip()[:100]} (a switch\'s default: {", ".join(ks)})')
                elif p.endswith('.js') and any(re.search(r'\bcfg\??\.%s\b' % k, t) for k in self.reg_cfg):
                    self.fire('switch', f'{p}: {s} {t.strip()[:100]} (a switch\'s cfg seam)')
                if p != CONFIG_FILE and s == '+' and p.endswith(('.js', '.mjs')) and (new := [x for x in self.new_table_bools(p, ln, t) if x not in self.reg_keys]):
                    self.fire('switch', f'{p}: + {t.strip()[:100]} (a new true/false key in a top-level table: {", ".join(new)}; a new switch?)')
                if p == CONFIG_FILE and s == '+' and (new := self.new_bool_keys(ln, t)):
                    self.fire('switch', f'{CONFIG_FILE}: + {t.strip()[:100]} (a new true/false setting: {", ".join(new)}; a new switch?)')
        for p, name in self.changed_fns():
            if name in self.reg_fns:
                self.fire('switch', f'{name} ({p}): a function the registry\'s off() patches')

    def table_keys_at(self, ref, p):
        """{table name: {keys}} and [(start, end, name)] for the top-level tables of a file at ref."""
        k = ('tablekeys', ref, p)
        if k not in self.r.cache:
            src = self.r.show(ref, p) or ''
            lines = src.split('\n')
            ranges = [r for m in re.finditer(r'^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*[{\[]', src, re.M)
                      for r in fn_ranges_of_table(src, m)]
            keys = {}
            for a, b, name in ranges:
                body = '\n'.join(lines[a - 1:b])
                keys.setdefault(name, set()).update(re.findall(r'\b(\w+)\s*:', re.sub(r'(?<![:\w])//.*', '', body)))
            self.r.cache[k] = (keys, ranges)
        return self.r.cache[k]

    def new_table_bools(self, p, ln, t):
        """True/false keys on an added line of a top-level table in an app JS file that the same table at the base doesn't
        have: a new switch outside the settings file (2026-11-24: a helper's new keys in a module's table printed
        `switch: -`; compared table by table, so a name used elsewhere in the file doesn't hide it: Tod's tripwire)."""
        _, ranges = self.table_keys_at(self.head, p)
        name = next((n for a, b, n in ranges if a <= ln <= b), None)
        if name is None:
            return []
        base, _ = self.table_keys_at(self.base, p)
        code = re.sub(r'(?<![:\w])//.*', '', t)
        return sorted({x for x in re.findall(r'\b(\w+)\s*:\s*(?:true|false)\b', code)} - base.get(name, set()))

    def new_bool_keys(self, ln, t):
        """Keys set to true or false on an added settings-file line (head line ln) that the base's settings file doesn't have in
        the same top-level section: a new switch (2026-11-24: a helper's new `key: true` printed `switch: -`; the registry
        entry comes after the build). A key another section uses doesn't hide it (Tod's tripwire)."""
        code = lambda x: re.sub(r'(?<![:\w])//.*', '', x)  # a comment, not the // of a URL
        def pairs(src):
            sec, out = None, set()
            for line in src.splitlines():
                if (m := re.match(r'^    (\w+)\s*:\s*[{\[]', line)):
                    sec = m.group(1)
                out |= {(sec, k) for k in re.findall(r'\b(\w+)\s*:', code(line))}
            return out
        def section(src, n):
            sec = None
            for line in src.splitlines()[:n]:
                if (m := re.match(r'^    (\w+)\s*:\s*[{\[]', line)):
                    sec = m.group(1)
            return sec
        kb, kh = ('basecfg', self.base), ('headcfg', self.head)
        if kb not in self.r.cache:
            self.r.cache[kb] = pairs(self.r.show(self.base, CONFIG_FILE) or '')
        if kh not in self.r.cache:
            self.r.cache[kh] = self.r.show(self.head, CONFIG_FILE) or ''
        sec = section(self.r.cache[kh], ln)
        return sorted({k for k in re.findall(r'\b(\w+)\s*:\s*(?:true|false)\b', code(t)) if (sec, k) not in self.r.cache[kb]})

    def in_table(self, p, ref, ln):
        k = ('tables', ref, p)
        if k not in self.r.cache:
            src = self.r.show(ref, p)
            self.r.cache[k] = [r[:2] for m in re.finditer(r'^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*[{\[]', src, re.M)
                               for r in fn_ranges_of_table(src, m)]
        return any(a <= ln <= b for a, b in self.r.cache[k])

    def default_keys(self, p, sign, ln, t):
        """The registry's switch keys on a changed line (its own line number: 2026-11-19, two lines with one
        text, a local object's and the table's) of a top-level table (a default table) in an app JS file."""
        if not p.endswith(('.js', '.mjs')) or not self.in_table(p, self.head if sign == '+' else self.base, ln):
            return []
        return sorted(set(table_keys(t)) & self.reg_keys)

    def flip_pair(self, p, a, d):
        """A line pair that only flips switch defaults: true/false swapped, every flipped key the registry's."""
        B = lambda x: re.sub(r'\b(true|false)\b', 'B', x)
        if B(a[1]) != B(d[1]) or a[1] == d[1]:
            return False
        if p == CONFIG_FILE and (is_marked_switch(a[1]) or (k := re.match(r'\s*(\w+)\s*:', a[1])) and k.group(1) in self.reg_cfg):
            return True
        va, vd = (re.findall(r'(\w+)[\'"]?\s*:\s*(true|false)\b', x) for x in (a[1], d[1]))
        flipped = {ka for (ka, xa), (_, xd) in zip(va, vd) if xa != xd}
        return bool(flipped) and len(va) == len(vd) and flipped <= self.reg_keys and self.in_table(p, self.head, a[0])

    def shape(self):
        app = self.app()
        if not app:
            return None, None
        if all(len(f['add']) == len(f['del']) and all(self.flip_pair(p, a, d) for a, d in zip(f['add'], f['del']))
               for p, f in app.items()):
            return 'flip', None
        if not any(f['add'] for f in app.values()):
            guards = []
            for p, f in app.items():
                dels = {ln for ln, _ in f['del']}
                rng = self.r.ranges(self.base, p)
                for ln, t in f['del']:
                    inner = [r for r in rng if r[0] <= ln <= r[1]]
                    whole = inner and min(inner, key=lambda r: r[1] - r[0])[0] in dels
                    if GUARD.search(code_mask(t)) and not whole:
                        guards.append(f'{p}:{ln}: {t.strip()[:80]}')
            if guards:
                return None, 'deletes a guard, early return or back path inside a live function, not dead code: ' + '; '.join(guards[:4])
            return 'removal', None
        return None, None

    def run(self):
        self.reach(); self.layout_drawn(); self.tests(); self.switch()
        shape, why = self.shape()
        trig = [t for t in ('reach', 'layout', "what's drawn", 'tests', 'switch') if t in self.fires]
        if shape == 'flip':
            trig = [t for t in trig if t != 'switch']  # on a flip the switch trigger adds only the e2e with it on
        rig = any(todconfig.match(p, RIG) for p in self.diff)
        if trig:
            tier = 'full: ' + ', '.join(trig)
        elif shape:
            tier = f'fast {shape} (candidate: Tod names the shape: ' + (
                'the earlier review and e2e or comparison ran with it on)' if shape == 'flip' else 'the code is dead: no callers, or the switch retired)')
        elif self.app() or rig or any(p.startswith(TESTS) for p in self.diff):
            tier = 'standard'
        else:
            tier = 'none (no app, test or rig lines)'
        return {'base': self.base, 'head': self.head, 'fires': self.fires, 'leads': self.leads, 'shape': shape,
                'not_shape': why, 'triggers': trig, 'tier': tier, 'app_files': sorted(self.app())}


def top_decls(src):
    """(start line, end line, name) of each top-level const/let/var statement (column 0, export allowed)."""
    m, out = code_mask(src), []
    for d in re.finditer(r'^(export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*', m, re.M):
        j, depth = d.end(), 0
        if d.group(1) and m[j:j + 1] in ('{', '['):
            continue  # an exported table: const_reach follows its changed keys
        while j < len(m):
            c = m[j]
            if c in '([{': depth += 1
            elif c in ')]}': depth -= 1
            elif depth <= 0 and (c == ';' or c == '\n' and not re.match(r'\s*[.?:+\-*/|&]', m[j + 1:j + 40])):
                break
            j += 1
        out.append((m.count('\n', 0, d.start()) + 1, m.count('\n', 0, j) + 1, d.group(2)))
    return out


def fn_ranges_of_table(src, m):
    m2 = code_mask(src)
    j, depth = m.end() - 1, 0
    while j < len(m2):
        if m2[j] in '{[': depth += 1
        elif m2[j] in '}]':
            depth -= 1
            if depth == 0: break
        j += 1
    yield (src.count('\n', 0, m.start()) + 1, src.count('\n', 0, j) + 1, m.group(1))


def main(argv=None):
    ap = argparse.ArgumentParser(description='A diff\'s verification triggers and tier (CLAUDE.md, Verification tiers).')
    ap.add_argument('base'); ap.add_argument('head', nargs='?', default='HEAD')
    ap.add_argument('--json', action='store_true'); ap.add_argument('--repo', default=os.getcwd())
    a = ap.parse_args(argv)
    cfg = todconfig.load(todconfig.find_repo(a.repo))
    todconfig.warn(cfg)
    configure(cfg)
    r = Repo(a.repo)
    for ref in (a.base, a.head):
        if not r.git('rev-parse', '-q', '--verify', ref + '^{commit}'):
            print(f'tier.py: no commit {ref}', file=sys.stderr); return 2
    res = Tier(r, a.base, a.head).run()
    if a.json:
        print(json.dumps(res, indent=1)); return 0
    print(f'tier.py {a.base}..{a.head}: {len(res["app_files"])} app files')
    if not os.path.exists(os.path.join(cfg.repo, todconfig.NAME)):
        print(f'note: no {todconfig.NAME} at {cfg.repo}: app files are the default ({", ".join(APP)}); a diff outside them reads as tier none')
    for t in ('reach', 'layout', "what's drawn", 'tests', 'switch'):
        ws = res['fires'].get(t, [])
        print(f'{t}: {"FIRES" if ws else "-"}')
        for w in ws[:15]: print(f'  {w}')
        if len(ws) > 15: print(f'  … {len(ws) - 15} more')
    for l in res['leads']: print(f'lead: {l}')
    if res['shape']: print(f'shape: {res["shape"]} candidate')
    if res['not_shape']: print(f'shape: not a removal: {res["not_shape"]}')
    print(f'tier: {res["tier"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
