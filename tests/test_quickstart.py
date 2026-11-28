"""The Quick start as a stranger meets it: what adopt.py says it staged and copies, the lane check's first flags in an
adopted repository (heal not run yet, a Production line the restamp fixes, the disk) and in a clone of Tod itself."""
import json, os, shutil, subprocess, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util

ADOPT = os.path.join(util.HOME, 'tools', 'adopt.py')
ENV = {k: v for k, v in os.environ.items() if k not in ('TOD_REPO', 'TOD_SELFTEST')}


def run(cwd, *cmd, env=None):
    r = subprocess.run(list(cmd), cwd=cwd, capture_output=True, text=True, env={**ENV, **(env or {})}, timeout=120)
    return r.returncode, r.stdout + r.stderr


class Adopted(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(config=False, bare_remote=False); self.addCleanup(self.r.close)
        self.r.write('package.json', json.dumps({'version': '0.1.0'})); self.r.commit('app')
        self.out = run(self.r.d, sys.executable, ADOPT, self.r.d)[1]

    def lanes(self, env=None):
        return run(self.r.d, sys.executable, 'tod/tools/tod/lanes.py', env=env)[1]

    def test_adopt_names_what_it_stages_and_leaves_out_its_own_publishing_notes(self):
        self.assertIn('staged .scratch/tod/harness-log.jsonl', self.out)
        self.assertIn('A  .scratch/tod/harness-log.jsonl', self.r.git('status', '--porcelain'))
        self.assertTrue(os.path.exists(os.path.join(self.r.d, 'tod', 'docs', 'playbook.md')))
        self.assertFalse(os.path.exists(os.path.join(self.r.d, 'tod', 'docs', 'github-settings.md')))
        self.assertIn('--restamp', self.out[self.out.index('Next'):])          # restamp, then the commit, in that order
        self.assertLess(self.out.index('--restamp', self.out.index('Next')), self.out.index('git add'))

    def test_the_first_lane_check_says_heal_has_not_run_and_heal_clears_it(self):
        self.assertIn('heal has never run here', self.lanes())
        self.r.git('add', 'tod', 'tod.config.json', 'CLAUDE.md', 'TOD.md', '.scratch', '.gitattributes')
        self.r.git('commit', '-q', '-m', 'Adopt Tod')                         # through the real hook
        rc, out = run(self.r.d, sys.executable, 'tod/tools/harness/hlog.py', 'heal', env={'TOD_SELFTEST': '1'})
        self.assertEqual(rc, 0, out)
        self.assertNotIn('heal has never run here', self.lanes())

    def test_an_empty_change_log_still_names_heal(self):
        open(os.path.join(self.r.d, '.scratch', 'tod', 'harness-log.jsonl'), 'w').close()
        self.assertIn('last good never; 0 change(s) since', self.lanes()); self.assertIn('heal has never run here', self.lanes())

    def test_a_production_line_behind_the_ship_branch_names_the_restamp(self):
        remote = os.path.join(self.r.tmp.name, 'remote.git')
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', remote], check=True)
        self.r.git('remote', 'add', 'origin', remote)
        self.r.commit('Adopt Tod'); self.r.git('push', '-q', 'origin', 'main'); self.r.git('fetch', '-q', 'origin')
        out = self.lanes()
        self.assertIn('Production says v0.0.0', out)
        self.assertIn('fix: python3 tod/tools/adopt.py . --restamp', out)
        run(self.r.d, sys.executable, 'tod/tools/adopt.py', '.', '--restamp')
        out = self.lanes()
        self.assertNotIn('Production says', out); self.assertNotIn('--restamp', out)

    def test_the_disk_flag_is_worded_for_any_project(self):
        site = os.path.join(self.r.tmp.name, 'site'); os.makedirs(site)
        with open(os.path.join(site, 'sitecustomize.py'), 'w') as f:
            f.write('import shutil, collections\nU = collections.namedtuple("U", "total used free")\n'
                    'shutil.disk_usage = lambda p: U(100 * 2**30, 90 * 2**30, 10 * 2**30)\n')
        out = self.lanes(env={'PYTHONPATH': site})
        self.assertIn('== DISK 90% used, 10.0 GB free: remove worktrees of merged branches', out)
        self.assertNotIn('review extractions', out); self.assertNotIn('live/', out)


class TodItself(unittest.TestCase):
    def test_a_clone_of_tod_itself_is_not_asked_for_the_hook(self):
        r = util.Repo(config=False); self.addCleanup(r.close)
        shutil.rmtree(r.d); shutil.copytree(util.HOME, r.d, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        r.git('init', '-q', '-b', 'main')
        rc, out = run(r.d, sys.executable, 'tools/tod/lanes.py')
        self.assertIn('== before ending the turn', out)
        self.assertNotIn('HOOK NOT INSTALLED', out)


if __name__ == '__main__':
    unittest.main()
