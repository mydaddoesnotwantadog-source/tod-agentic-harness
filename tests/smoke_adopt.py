"""Smoke test: adopt Tod in an empty repository and run each tool there (python3 -m unittest discover -s tests -p 'smoke_*.py').

Not run by selftest.py (it runs the self-test itself). Each step must exit 0 with output that shows it did its job.
"""
import json, os, subprocess, sys, tempfile, unittest

HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Adopt(unittest.TestCase):
    def sh(self, *cmd, ok=True):
        env = {k: v for k, v in os.environ.items() if k not in ('TOD_REPO', 'TOD_SELFTEST')}
        r = subprocess.run(list(cmd), cwd=self.repo, capture_output=True, text=True, env=env, timeout=300)
        if ok:
            self.assertEqual(r.returncode, 0, f'{" ".join(cmd)}\n{r.stdout}{r.stderr}')
        return r.returncode, r.stdout + r.stderr

    def test_adopt_and_run_every_tool(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.repo = os.path.realpath(os.path.join(tmp.name, 'app')); os.makedirs(self.repo)
        self.sh('git', 'init', '-q', '-b', 'main')
        self.sh('git', 'config', 'user.email', 'tod@example.invalid'); self.sh('git', 'config', 'user.name', 'Tod smoke')
        self.sh('git', 'config', 'commit.gpgsign', 'false')
        os.makedirs(os.path.join(self.repo, 'src'))
        with open(os.path.join(self.repo, 'src', 'app.js'), 'w') as f:
            f.write('export function a() { return 1; }\n')
        self.sh('git', 'add', '-A'); self.sh('git', 'commit', '-q', '-m', 'the app')
        base = self.sh('git', 'rev-parse', 'HEAD')[1].strip()

        # 1. adopt: the copy, the starting files, the hook, the log entry
        rc, out = self.sh(sys.executable, os.path.join(HOME, 'tools', 'adopt.py'), self.repo)
        for want in ('copied Tod', 'tod.config.json', 'CLAUDE.md', 'TOD.md', 'HANDOFF.md', 'gate-standing.md', 'core.hooksPath = tod/tools/hooks',
                     'logged the adoption', 'git add tod/ tod.config.json CLAUDE.md TOD.md .scratch .gitattributes && git commit -m "Adopt Tod"'):
            self.assertIn(want, out)
        self.assertNotIn('LOG FAILED', out)
        for f in ('tod/tools/tod/lanes.py', 'tod/docs/playbook.md', 'tod.config.json', 'CLAUDE.md', '.scratch/HANDOFF.md',
                  '.scratch/tod/tripwire-log.md', '.scratch/tod/harness-log.jsonl', '.gitattributes'):
            self.assertTrue(os.path.exists(os.path.join(self.repo, f)), f)
        self.assertFalse(os.path.exists(os.path.join(self.repo, 'tod', '.git')))
        # a second run overwrites nothing
        self.assertIn('kept', self.sh(sys.executable, os.path.join(HOME, 'tools', 'adopt.py'), self.repo)[1])

        # 2. a minimal config, checked
        with open(os.path.join(self.repo, 'tod.config.json'), 'w') as f:
            json.dump({'app_files': ['src/'], 'lockfile': None, 'version': None}, f)
        self.sh(sys.executable, 'tod/tools/harness/todconfig.py', '--check')

        # 3. the adopting commit goes through the real hook (the handoff's stamp, the logged harness change)
        self.sh('git', 'add', 'tod', 'tod.config.json', 'CLAUDE.md', 'TOD.md', '.scratch', '.gitattributes'); self.sh('git', 'commit', '-q', '-m', 'Adopt Tod')
        self.assertEqual(self.sh('git', 'status', '--porcelain')[1].strip(), '')

        # 4. the hook then refuses an unlogged harness change and a stale handoff, and lets an app change through
        with open(os.path.join(self.repo, 'CLAUDE.md'), 'a') as f:
            f.write('\nA new rule.\n')
        self.sh('git', 'add', '-A')
        rc, out = self.sh('git', 'commit', '-q', '-m', 'unlogged', ok=False)
        self.assertNotEqual(rc, 0); self.assertIn('no new entry', out)
        self.sh('git', 'checkout', '-q', 'HEAD', '--', 'CLAUDE.md')
        with open(os.path.join(self.repo, '.scratch', 'HANDOFF.md')) as f:
            hand = f.read()
        with open(os.path.join(self.repo, '.scratch', 'HANDOFF.md'), 'w') as f:
            f.write(hand.replace('**Last updated:** 20', '**Last updated:** 19'))
        self.sh('git', 'add', '-A')
        rc, out = self.sh('git', 'commit', '-q', '-m', 'stale handoff', ok=False)
        self.assertNotEqual(rc, 0); self.assertIn('handoff check', out)
        self.sh('git', 'checkout', '-q', 'HEAD', '--', '.scratch/HANDOFF.md')
        with open(os.path.join(self.repo, 'src', 'app.js'), 'a') as f:
            f.write('export function b() { return a() + a(); }\nexport function c() { return a(); }\n')
        self.sh('git', 'add', '-A'); self.sh('git', 'commit', '-q', '-m', 'an app change')

        # 5. each tool, in the adopted repository
        rc, out = self.sh(sys.executable, 'tod/tools/harness/selftest.py')
        self.assertIn('selftest: ok', out)
        for line in ('ok   config', 'ok   syntax', 'ok   lanes', 'ok   hook', 'ok   CLAUDE.md', 'ok   harness tests'):
            self.assertIn(line, out)
        rc, out = self.sh(sys.executable, 'tod/tools/tod/lanes.py')
        for want in ('== lanes (.scratch/HANDOFF.md)', '| Lane |', '== ready to start', '== harness: last good', '== before ending the turn'):
            self.assertIn(want, out)
        ready = out[out.index('== ready to start') + 17:]
        self.assertEqual(ready[:ready.index('\n==')].strip(), '(nothing listed)')               # an honest empty state, no sample rows read as real
        for sample in ('BRIEF MISSING', 'TIER CHECK SKIPPED', 'helper row(s)', 'UNREAD ROW', 'HOOK NOT INSTALLED', 'REPORT WITHOUT'):
            self.assertNotIn(sample, out)
        self.assertIn('none logged', out)                                                        # the tripwire log ships with no row
        self.assertNotIn('(no "Ready to start" list)', out); self.assertNotIn('(no lane table)', out)   # the template's shapes are read
        self.assertNotIn('Traceback', out); self.assertNotIn('== CONFIG', out); self.assertNotIn('no tod.config.json', out)
        rc, out = self.sh(sys.executable, 'tod/tools/tod/tier.py', base)
        self.assertIn('1 app files', out); self.assertIn('tier: standard', out)
        rc, out = self.sh(sys.executable, 'tod/tools/tod/brief.py', 'FixTod', '--kind', 'builder', '--base', 'main', '--stdout')
        self.assertIn('# FixTod brief', out); self.assertIn('Tier: standard', out)
        self.assertIn('tod/tools/tod/tier.py main', out); self.assertIn('tod/prompts/tripwire.md', out)
        rc, out = self.sh(sys.executable, 'tod/tools/harness/hlog.py', 'heal')
        self.assertIn('heal: self-test ok', out)
        rc, out = self.sh(sys.executable, 'tod/tools/harness/hlog.py', 'list')
        self.assertIn('Adopt Tod', out)

        # 6. every command the README's quick start gives for the adopted repository runs here
        with open(os.path.join(HOME, 'README.md'), encoding='utf-8') as f:
            readme = f.read()
        block = readme[readme.index('## Quick start'):]
        block = block[block.index('```sh') + 5:]
        block = block[:block.index('```')]
        cmds = [l.split('#')[0].strip() for l in block.splitlines() if l.strip().startswith('python3 tod/')]
        self.assertGreaterEqual(len(cmds), 2, block)
        for c in cmds:
            self.sh(sys.executable, *c.split()[1:])
        self.assertIn('python3 tod-src/tools/adopt.py', block)
        self.assertIn('claude "Read tod/AGENTS.md', block)
        self.assertLessEqual(len([l for l in block.splitlines() if l.strip()]), 5)   # a quick start of five commands or fewer


    def test_a_repo_with_its_own_claude_md_follows_the_quick_start(self):
        """The usual Claude Code user: a CLAUDE.md already committed. adopt.py keeps it and appends the rule sections, and
        the Quick start's restamp, commit and heal then pass, with the user's own lines still first."""
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.repo = os.path.realpath(os.path.join(tmp.name, 'app')); os.makedirs(self.repo)
        self.sh('git', 'init', '-q', '-b', 'master')
        self.sh('git', 'config', 'user.email', 'tod@example.invalid'); self.sh('git', 'config', 'user.name', 'Tod smoke')
        self.sh('git', 'config', 'commit.gpgsign', 'false')
        mine = '# My project\n\nUse tabs. Run make test before a commit.\n'
        with open(os.path.join(self.repo, 'CLAUDE.md'), 'w') as f:
            f.write(mine)
        self.sh('git', 'add', '-A'); self.sh('git', 'commit', '-q', '-m', 'mine')
        rc, out = self.sh(sys.executable, os.path.join(HOME, 'tools', 'adopt.py'), self.repo)
        self.assertIn('merged CLAUDE.md: appended ## How to work, ## Helpers, ## Verification tiers', out)
        with open(os.path.join(self.repo, 'CLAUDE.md')) as f:
            md = f.read()
        self.assertTrue(md.startswith(mine), md[:200])
        with open(os.path.join(HOME, 'README.md'), encoding='utf-8') as f:
            readme = f.read()
        qs = readme[readme.index('## Quick start'):readme.index('## Three ideas')]
        second = qs.split('```sh')[2].split('```')[0]                                 # restamp, then the commit
        for line in [l.strip() for l in second.splitlines() if l.strip()]:
            for part in line.split(' && '):
                cmd = part.replace('"Adopt Tod"', 'Adopt-Tod').split()
                self.sh(sys.executable if cmd[0] == 'python3' else cmd[0], *cmd[1:])
        self.assertEqual(self.sh('git', 'status', '--porcelain')[1].strip(), '')
        rc, out = self.sh(sys.executable, 'tod/tools/harness/hlog.py', 'heal')
        self.assertIn('heal: self-test ok', out)
        rc, out = self.sh(sys.executable, 'tod/tools/harness/selftest.py')
        self.assertIn('ok   CLAUDE.md', out); self.assertIn('selftest: ok', out)


if __name__ == '__main__':
    unittest.main()
