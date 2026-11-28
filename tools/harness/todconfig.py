#!/usr/bin/env python3
"""Every project value Tod's tools read, from one file: tod.config.json at the adopting repository's root.

    python3 tools/harness/todconfig.py [--repo DIR]      print the effective config (defaults filled in) as JSON
    python3 tools/harness/todconfig.py --check           exit 1, naming each problem, when the file is wrong

A tool calls `load()` and reads keys with `cfg['working_branch']`, `cfg.path('handoff')`. A key the file leaves out takes
the default below; an unknown top-level key is reported by --check (a typo would otherwise read as the default, silently).
docs/config.md describes each key. Python 3 standard library only.

Where things are:
  HOME   the folder Tod was copied to (the one holding tools/, docs/, templates/): found from this file.
  repo   the adopting repository: $TOD_REPO, else the git top level above HOME, else HOME itself.
  install  HOME relative to the repo ('' when Tod is the repository, e.g. a clone of Tod itself).
"""
import fnmatch, json, os, re, subprocess, sys

HOME = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NAME = 'tod.config.json'

DEFAULTS = {
    # branches
    'remote': 'origin',
    'working_branch': 'main',            # docs, tooling, briefs and the handoff live here
    'ship_branch': 'main',               # a push here ships (deploys); may equal working_branch
    'side_branch_prefix': 'tod/',        # every helper's branch: tod/<job>
    'gate_branch_prefix': 'tod/gate-',   # a release's gate branch: never a builder's
    'assembly_branch_prefix': 'tod/assembly-',
    # state files (repo-relative); null = derived from `scratch`
    'scratch': '.scratch/tod',
    'handoff': '.scratch/HANDOFF.md',
    'handoff_archive': None,             # <scratch>/handoff-archive.md
    'tripwire_log': None,                # <scratch>/tripwire-log.md
    'harness_log': None,                 # <scratch>/harness-log.jsonl
    'ledger': None,                      # <scratch>/ledger.md
    'owner_questions': None,             # <scratch>/owner-questions.md
    'owner_digest': None,                # <scratch>/owner-digest.md
    'roadmap': None,                     # <scratch>/roadmap.json
    'session_file': None,                # <scratch>/tod-session.txt: the coordinating session's id, one line
    'review_prompts': None,              # <scratch>/review-prompts/: second-vendor prompts, open.txt lists the open ones
    'claude_md': 'CLAUDE.md',
    'claude_md_sections': ['## How to work', '## Helpers', '## Verification tiers'],
    'tod_md': 'TOD.md',                  # the coordinator-only rules (templates/TOD.md), read at start and after a compaction
    'playbook': None,                    # <install>/docs/playbook.md
    'overview': None,                    # a page that must match the playbook (its footer: "Matches playbook: <hash>"); null = no check
    # roles
    'helper_suffix': 'Tod',              # helpers are <Job>Tod
    'non_builder_helpers': ['Gate', 'Full'],   # name prefixes that hold no builder lane
    'builder_lanes': 4,                  # child slots for builders
    'heartbeat': {'cron': '7 * * * *', 'handoff_stale_minutes': 75},
    'models': {'coordinator': 'fable', 'helper': 'default', 'helper_large': 'fable', 'tripwire': 'sonnet',
               'pre_ship_review': 'fable'},
    'commit_trailer': '',                # appended to the tools' own commits (heal, undo); {session} = session_file's line
    # the app
    'app_files': ['src/'],               # a folder ends in /, else an exact path or a glob (fnmatch)
    'ship_only_files': [],               # extra paths that reach the working branch only with a ship (lockfiles, manifests)
    'version': {'file': 'package.json', 'key': 'version'},   # null = the handoff's Production line is checked by hash only
    'ship_subject': r'(?:Release )?v\d+\.\d+\.\d+:',  # a ship commit's subject on the ship branch (regex, matched at its start)
    'commands': {'install': 'npm ci', 'test': 'npm test', 'e2e': '', 'compare': '', 'compare_quick': '', 'ship': '',
                 'harness_tests': ''},
    'lockfile': {'file': 'package-lock.json', 'installed': 'node_modules/.package-lock.json'},   # null = no check
    'heavy_job_pattern': r'run_all\.sh|\.e2e\.|npm run e2e',   # a rig or e2e process on the coordinator's machine (regex)
    'merge_resolvers': {},               # {path: command} run on a conflicted file at assembly (a stamp tool); rc 0 = resolved
    # tier.py
    'tier': {
        'code': None,                    # where call sites, classes and constants are looked up; null = app_files
        'tests': 'tests/',
        'e2e': 'tests/e2e',
        'rig': [],                       # comparison rig folders: a change there is a standard-path change
        'registry': None,                # the switch registry (examples/switches.mjs pattern); null = no registry
        'config_file': None,             # the app's settings file, where a switch's default lives
        'switch_marker': r'\(switch [A-Z]',   # a comment that marks a settings line as a switch (regex)
        'switch_files': [],              # files whose `key: true|false` lines are switch defaults (switch_defaults.py)
        'layout_files': [],              # any change here fires the layout trigger
        'layout_exempt': [],             # folders already covered by layout_files, skipped by the line-level layout check
        'markup': [],                    # HTML files holding inline <style> rules
        'main_screen': None,             # regex: selectors or paths of the screen where newly shown text needs a look
        'formatter_prefix': 'fmt',       # a changed function with this prefix draws text into a box
        'stamp': None,                   # {'file': 'src/build.js', 'line': "^export const BUILD = '"}: a build stamp line, never a change
    },
    # brief.py
    'brief': {
        'paths': {'critical': 'the critical path', 'server': 'server and UI', 'ui': 'server and UI'},
        'time_box': {'builder': 90, 'gate': 60, 'measure': 60, 'docs': 45, 'harness': 60},
        'second_vendor_cli': '',         # the command a helper must never run, named in every brief; '' = not named
        'never_production': 'Never touch production data, hosting settings, env vars or secrets: everything runs against '
                            "the tests' stand-in store.",
        'checks': {'builder': [], 'critical': [], 'ui': [], 'measure': []},   # extra project check lines, per kind or path
        'layout_viewports': '',          # e.g. "320×568 and 390×844": named in a ui brief's layout check
        'gate_brief': None,              # the standing gate brief; null = <scratch>/gate-standing.md
        'regate_full': [],               # app paths whose change makes a re-gate owe the full rigs, not the quick comparison
    },
    # the red team
    'red_team': {'prompt_days': 3, 'prompts_owed_hours': 48},
    # the harness change log
    'harness': {'core': None, 'logged': None},   # null = the defaults in harness_paths()
}


class Config(dict):
    repo = ''
    install = ''
    problems = ()

    def path(self, key):
        """A state file's absolute path (derived from `scratch` when the config leaves it null)."""
        return os.path.join(self.repo, self.rel(key))

    def rel(self, key):
        v = self.get(key)
        if v:
            return v
        derived = {'handoff_archive': 'handoff-archive.md', 'tripwire_log': 'tripwire-log.md', 'harness_log': 'harness-log.jsonl',
                   'ledger': 'ledger.md', 'owner_questions': 'owner-questions.md', 'owner_digest': 'owner-digest.md',
                   'roadmap': 'roadmap.json', 'session_file': 'tod-session.txt', 'review_prompts': 'review-prompts'}
        if key in derived:
            return self['scratch'].rstrip('/') + '/' + derived[key]
        if key == 'playbook':
            return self.inst('docs/playbook.md')
        if key == 'gate_brief':
            return self['brief'].get('gate_brief') or self['scratch'].rstrip('/') + '/gate-standing.md'
        return v

    def inst(self, rel):
        """A path inside Tod's own folder, repo-relative (forward slashes)."""
        return (self.install + '/' + rel).lstrip('/') if self.install else rel

    def ref(self, branch_key):
        """'origin/main' for 'working_branch' or 'ship_branch'."""
        return f"{self['remote']}/{self[branch_key]}"

    def is_app(self, p):
        return match(p, self['app_files'])

    def helper_re(self, digits=True):
        return r'[A-Z][A-Za-z0-9]*' + re.escape(self['helper_suffix']) + (r'\d*' if digits else '')

    def harness_paths(self):
        h = self.get('harness') or {}
        core = h.get('core')
        if core is None:
            core = [self.inst('tools/harness/'), self.inst('tools/hooks/'), NAME, '.claude/settings.json']
        logged = h.get('logged')
        if logged is None:   # everything Tod ships (the core wins for its two folders); in a clone of Tod itself, its folders and root docs
            logged = [self['claude_md'], self['tod_md']]
            logged += [self.install + '/'] if self.install else ['tools/', 'workflows/', 'prompts/', 'docs/', 'templates/', 'examples/',
                                                                 'tests/', 'assets/', 'AGENTS.md', 'README.md', 'llms.txt', 'tod.config.example.json']
        return {'core': core, 'logged': logged}

    def session(self):
        try:
            with open(self.path('session_file'), encoding='utf-8') as f:
                return f.read().split()[0]
        except (OSError, IndexError):
            return None

    def trailer(self):
        t = self.get('commit_trailer') or ''
        return t.replace('{session}', self.session() or '') if t else ''


def match(p, patterns):
    """p matches a pattern list: 'dir/' is everything under it, else an exact path or an fnmatch glob."""
    for pat in patterns or ():
        if pat.endswith('/'):
            if p.startswith(pat):
                return True
        elif p == pat or (any(c in pat for c in '*?[') and fnmatch.fnmatchcase(p, pat)):
            return True
    return False


def find_repo_of(d):
    """The git top level above d, or None."""
    try:
        r = subprocess.run(['git', '-C', d, 'rev-parse', '--show-toplevel'], capture_output=True, text=True, timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            return os.path.realpath(r.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def find_repo(start=None):
    """The adopting repository: the git top level above `start` when given (a --repo argument, a worktree's cwd), else
    $TOD_REPO, else the top level above Tod's own folder, else that folder."""
    if start:
        return find_repo_of(start) or os.path.realpath(start)
    env = os.environ.get('TOD_REPO')
    if env:
        return os.path.realpath(env)
    return find_repo_of(HOME) or os.path.realpath(HOME)


# What a key whose default is null (or a nullable object) must be when the file gives it.
SHAPES = {'version': dict, 'lockfile': dict, 'tier.stamp': dict, 'harness.core': list, 'harness.logged': list,
          'tier.registry': str, 'tier.config_file': str, 'tier.main_screen': str, 'tier.code': list, 'overview': str,
          'playbook': str, 'brief.gate_brief': str}
NAMES = {dict: 'object', list: 'list', str: 'string', int: 'number', float: 'number', bool: 'true/false'}


def _merge(base, over, where, problems):
    out = dict(base)
    for k, v in over.items():
        if k not in base:
            if not k.startswith('_'):
                problems.append(f'{where}{k}: not a key Tod reads (docs/config.md lists them)')
            continue
        b = base[k]
        want = SHAPES.get(where + k) or (type(b) if b is not None else None)
        if v is None:
            if b is None or (where + k) in SHAPES:
                out[k] = None
            else:
                problems.append(f'{where}{k}: null given, {NAMES.get(type(b), type(b).__name__)} expected; the default is used')
            continue
        number = want in (int, float) and isinstance(v, (int, float)) and not isinstance(v, bool)
        if want is not None and not isinstance(v, want) and not number or (want is int and isinstance(v, bool)):
            problems.append(f'{where}{k}: {NAMES.get(type(v), type(v).__name__)} given, {NAMES.get(want, want.__name__)} expected; the default is used')
            continue
        if isinstance(v, list) and not all(isinstance(x, str) for x in v):
            problems.append(f'{where}{k}: a list of strings expected; the default is used')
            continue
        if isinstance(b, dict) and b and k not in ('merge_resolvers',):
            out[k] = _merge(b, v, f'{where}{k}.', problems)
        else:
            out[k] = v
    return out


def load(repo=None, text=None, install=None):
    """The effective config. `repo`: the adopting repository (default find_repo()). `install`: Tod's
    folder inside it, when repo is another checkout than the one this file is in. `text`: the file's content, when the
    caller reads it from a commit rather than the working tree. A broken file is a problem named in cfg.problems, and the
    defaults are used: a check that can't read its config must say so, never read as nothing to check."""
    repo = os.path.realpath(repo) if repo else find_repo()
    problems, data = [], {}
    if text is None:
        try:
            with open(os.path.join(repo, NAME), encoding='utf-8') as f:
                text = f.read()
        except OSError:
            text = None
    if text is not None:
        try:
            data = json.loads(text)
            if not isinstance(data, dict):
                problems.append(f'{NAME}: not a JSON object; the defaults are used')
                data = {}
        except ValueError as e:
            problems.append(f'{NAME}: {e}; the defaults are used')
    cfg = Config(_merge(DEFAULTS, data, '', problems))
    cfg.repo = repo
    home = os.path.realpath(HOME)
    if install is not None:   # another checkout of the same repository (a worktree): Tod sits at the same place in it
        cfg.install = install
    elif home == repo or home.startswith(repo + os.sep):
        cfg.install = '' if home == repo else os.path.relpath(home, repo).replace(os.sep, '/')
    else:   # repo is another checkout (a worktree, a stand-in): Tod sits where it sits in this file's own checkout
        own = find_repo_of(home)
        cfg.install = os.path.relpath(home, own).replace(os.sep, '/') if own and home != own and home.startswith(own + os.sep) else ''
    for k in ('ship_subject', 'heavy_job_pattern'):
        try:
            re.compile(cfg[k])
        except re.error as e:
            problems.append(f'{k}: not a regex ({e})')
    for k in ('switch_marker', 'main_screen'):
        try:
            re.compile(cfg['tier'][k] or '')
        except re.error as e:
            problems.append(f'tier.{k}: not a regex ({e})')
    if not isinstance(cfg['builder_lanes'], int) or cfg['builder_lanes'] < 1:
        problems.append('builder_lanes: a whole number of 1 or more; the default is used')
        cfg['builder_lanes'] = DEFAULTS['builder_lanes']
    st = cfg['tier'].get('stamp')
    if st and not (isinstance(st.get('file'), str) and isinstance(st.get('line'), str)):
        problems.append('tier.stamp: an object with "file" and "line" expected; ignored')
        cfg['tier']['stamp'] = None
    cfg.problems = tuple(problems)
    return cfg


def warn(cfg, out=None):
    """Print each config problem once per run (every tool calls this first)."""
    for p in cfg.problems:
        print(f'== CONFIG: {p}', file=out or sys.stderr)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '-h' in argv or '--help' in argv:
        print(__doc__)
        return 0
    repo = argv[argv.index('--repo') + 1] if '--repo' in argv[:-1] else None
    cfg = load(repo)
    if '--check' in argv:
        for p in cfg.problems:
            print(p)
        if not os.path.exists(os.path.join(cfg.repo, NAME)):
            print(f'{NAME}: not found at {cfg.repo}; every value is a default')
        return 1 if cfg.problems else 0
    warn(cfg)
    print(json.dumps({'_repo': cfg.repo, '_install': cfg.install or '.', '_harness': cfg.harness_paths(), **cfg}, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
