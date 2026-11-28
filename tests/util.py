"""Shared by the tests: a stand-in repository in a temp folder, and a runner for Tod's tools against it (TOD_REPO)."""
import json, os, subprocess, sys, tempfile, time

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(HOME, 'tools', 'tod')
HARNESS = os.path.join(HOME, 'tools', 'harness')
CONFIG = {
    'working_branch': 'main', 'ship_branch': 'main',
    'app_files': ['src/', 'index.html', 'style.css'],
    'version': {'file': 'package.json', 'key': 'version'},
    'lockfile': None,
    'tier': {'registry': 'rig/switches.mjs', 'config_file': 'src/config.js', 'switch_files': ['src/live.js'], 'rig': ['rig/'],
             'layout_files': ['src/ui/', 'index.html', 'style.css'], 'layout_exempt': ['src/ui/'], 'markup': ['index.html'],
             'main_screen': 'dash'},
    'harness': {'core': ['core/'], 'logged': ['CLAUDE.md', 'docs/']},
}


class Repo:
    """A git repository with a tod.config.json; write(), commit(), run a tool against it."""

    def __init__(self, config=None, bare_remote=False):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.realpath(os.path.join(self.tmp.name, 'repo'))
        os.makedirs(self.d)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.email', 'tod@example.invalid'); self.git('config', 'user.name', 'Tod test')
        self.git('config', 'commit.gpgsign', 'false')
        if config is not False:
            self.write('tod.config.json', json.dumps(CONFIG if config is None else config))
        if bare_remote:
            self.remote = os.path.join(self.tmp.name, 'remote.git')
            subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', self.remote], check=True)
            self.git('remote', 'add', 'origin', self.remote)

    def close(self):
        self.tmp.cleanup()

    def git(self, *a, check=True):
        r = subprocess.run(['git', '-C', self.d, *a], capture_output=True, text=True)
        if check and r.returncode:
            raise AssertionError(f'git {" ".join(a)}: {r.stdout}{r.stderr}')
        return r.stdout.strip()

    def write(self, rel, text):
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.d, rel), encoding='utf-8') as f:
            return f.read()

    def commit(self, msg='c', push=False):
        self.git('add', '-A'); self.git('commit', '-q', '--no-verify', '-m', msg)
        if push:
            self.git('push', '-q', 'origin', 'HEAD'); self.git('fetch', '-q', 'origin')
        return self.git('rev-parse', 'HEAD')

    def tool(self, script, *args, cwd=None, env=None):
        """(rc, stdout+stderr) of one of Tod's tools run against this repository."""
        path = script if os.path.isabs(script) else os.path.join(HARNESS if script in ('hlog.py', 'selftest.py', 'todconfig.py') else TOOLS, script)
        e = dict(os.environ, TOD_REPO=self.d, HOME=self.tmp.name, **(env or {}))   # HOME: no real transcripts or caches
        r = subprocess.run([sys.executable, path, *args], cwd=cwd or self.d, capture_output=True, text=True, env=e, timeout=120)
        return r.returncode, r.stdout + r.stderr


def stamp(offset=0):
    return time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + offset))


def handoff(when=None, production='v1.0.0** (main `0000000`', lanes='', extra=''):
    return (f'# Handoff\n\n**Last updated:** {when or stamp()} UTC by Tod\n\n## Live\n\n**Production: {production})\n\n'
            f'## Children\n\n| Lane | Helper | Session | Branch and brief | State |\n|---|---|---|---|---|\n{lanes}\n\n'
            f'## Ready to start\n\n1. Something ready.\n\n## For the owner\n\n{extra}\n\n## This machine\n\n- Heartbeat `hb-1`\n')
