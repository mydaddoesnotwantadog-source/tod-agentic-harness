"""One assertion for each lane-check and assembly flag the other tests don't reach (the tripwire, 2026-11-28: a flag whose
regex no longer matched the template's rows passed every test)."""
import json, os, subprocess, sys, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util

ROW = '| 1 | **FixTod** | `session_ABCDEFGHIJKLMNOPQRSTUVWX` | `tod/fix` from `main` · `.scratch/tod/fixtod-brief.md` | building |'


class Flags(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(util.CONFIG, working_branch='dev', ship_branch='main',
                        lockfile={'file': 'lock.json', 'installed': 'deps/.installed'})
        self.r = util.Repo(config=self.cfg, bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('package.json', json.dumps({'version': '1.0.0'})); self.r.write('src/app.js', 'let a = 1;\n')
        self.r.write('rig/switches.mjs', "export const SWITCHES = {\n    AA: { what: 'x', off(d) {} },\n};\n")
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard. tripwire\n')
        self.head = self.r.commit('v1.0.0: first', push=True)
        self.r.git('checkout', '-q', '-b', 'dev'); self.r.git('push', '-q', 'origin', 'dev'); self.r.git('fetch', '-q', 'origin')
        self.prod = f'v1.0.0** (main `{self.head[:7]}`'

    def lanes(self, lanes='', commit=True):
        self.r.write('.scratch/HANDOFF.md', util.handoff(production=self.prod, lanes=lanes))
        if commit:
            self.r.commit('handoff')
        rc, out = self.r.tool('lanes.py')
        self.assertEqual(rc, 0, out)
        return out

    def test_roadmap_gap_and_idle_lanes_with_todo_steps(self):
        self.r.tool('roadmap_push.py', 'init')
        out = self.lanes(lanes=ROW)
        self.assertIn('== ROADMAP GAP: FixTod is building and no roadmap step names it', out)
        self.assertIn('IDLE LANES: 3 of 4 builder lanes free while the roadmap has 1 todo steps', out)
        self.r.tool('roadmap_push.py', 'set', 'p1-1', 'active', 'FixTod')
        self.assertNotIn('ROADMAP GAP', self.lanes(lanes=ROW))

    def test_lanes_held(self):
        self.r.write('.scratch/HANDOFF.md', util.handoff(production=self.prod).replace('by Tod\n', 'by Tod. New lanes held: the weekly limit.\n'))
        self.r.commit('h')
        self.assertIn('== LANES HELD (New lanes held: the weekly limit)', self.r.tool('lanes.py')[1])

    def test_app_files_ahead_of_the_ship_branch(self):
        self.assertNotIn('APP FILES AHEAD', self.lanes())
        self.r.write('src/app.js', 'let a = 2;\n')
        self.assertIn('== APP FILES AHEAD OF main on dev: 1 (src/app.js)', self.lanes())

    def test_install_owed(self):
        self.r.write('lock.json', '{}\n')
        self.assertIn('INSTALL OWED', self.lanes())
        self.r.write('deps/.installed', 'x\n')
        future = time.time() + 5
        os.utime(os.path.join(self.r.d, 'deps/.installed'), (future, future))
        self.assertNotIn('INSTALL OWED', self.lanes())

    def test_move_to_a_child(self):
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', 'run_all.sh'], cwd=self.r.d)
        other = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', 'run_all.sh'], cwd=self.r.tmp.name)   # another project's rig
        self.addCleanup(other.wait); self.addCleanup(other.kill)
        self.addCleanup(p.wait); self.addCleanup(p.kill)
        time.sleep(0.3)
        out = self.lanes()
        self.assertIn('MOVE TO A CHILD: 1 rig', out)                          # this repository's only
        self.assertNotIn(str(other.pid), out)

    def test_a_rig_file_on_a_side_branch_only(self):
        self.r.git('checkout', '-q', '-b', 'tod/fix'); self.r.write('rig/new_probe.mjs', '1\n'); self.r.commit('rig')
        self.r.git('push', '-q', 'origin', 'tod/fix'); self.r.git('checkout', '-q', 'dev'); self.r.git('fetch', '-q', 'origin')
        out = self.lanes()
        self.assertIn('== HARNESS ON A BRANCH ONLY', out); self.assertIn('rig/new_probe.mjs', out)

    def test_a_merged_lane_branch_is_warned(self):
        self.r.git('branch', 'tod/fix'); self.r.git('push', '-q', 'origin', 'tod/fix'); self.r.git('fetch', '-q', 'origin')
        self.assertIn('lane row tod/fix: its branch is merged into dev', self.lanes(lanes=ROW))

    def test_a_review_prompt_owed_for_a_merged_branch(self):
        self.r.git('checkout', '-q', 'main')
        self.r.git('checkout', '-q', '-b', 'tod/fix'); self.r.write('src/b.js', '1\n'); self.r.commit('fix')
        self.r.git('checkout', '-q', 'main'); self.r.git('merge', '-q', '--no-ff', '-m', 'Merge tod/fix: the fix', 'tod/fix')
        self.r.git('push', '-q', 'origin', 'main'); self.r.git('checkout', '-q', 'dev'); self.r.git('fetch', '-q', 'origin')
        self.prod = f"v1.0.0** (main `{self.r.git('rev-parse', '--short', 'origin/main')}`"
        self.assertNotIn('REVIEW PROMPT OWED', self.lanes())                       # the project keeps no prompts folder
        self.r.write('.scratch/tod/review-prompts/open.txt', '')
        self.assertIn('REVIEW PROMPT OWED (1 merged builder branch(es) no prompt names): tod/fix', self.lanes())
        self.r.write('.scratch/tod/review-prompts/r1.md', '| `tod/fix` | `abc1234` |\n')
        self.assertNotIn('REVIEW PROMPT OWED', self.lanes())

    def test_a_brief_changed_since_start_and_a_path_on_the_coordinators_machine(self):
        first = self.r.git('rev-parse', '--short', 'HEAD')
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard. tripwire. Probes in /tmp/claude-0/x/probe.mjs\n')
        self.r.commit('brief changed')
        out = self.lanes(lanes=ROW.replace('fixtod-brief.md`', f'fixtod-brief.md` (`{first}`)'))
        self.assertIn('BRIEF CHANGED SINCE START: FixTod', out); self.assertIn("BRIEF NAMES TOD'S MACHINE: FixTod", out)

    def test_a_helper_in_neither_the_handoff_nor_the_archive(self):
        self.r.write('.scratch/tod/losttod-brief.md', '# LostTod brief\n'); self.r.commit('lost')
        self.assertIn('HELPER NOT IN THE HANDOFF OR ARCHIVE: fixtod, losttod', self.lanes())
        self.r.write('.scratch/tod/handoff-archive.md', 'Helpers done: FixTod, LostTod.\n')
        self.assertNotIn('HELPER NOT IN THE HANDOFF', self.lanes())

    def test_a_stale_handoff_and_an_overview_behind_the_playbook(self):
        self.r.write('.scratch/HANDOFF.md', util.handoff(when=util.stamp(-4 * 3600), production=self.prod)); self.r.commit('old')
        self.assertIn('== HANDOFF STALE', self.r.tool('lanes.py')[1])
        self.r.write('book.md', '# Book\n\n## One\n'); self.r.write('over.md', 'Matches playbook: 00000000\n')
        self.r.write('tod.config.json', json.dumps(dict(self.cfg, playbook='book.md', overview='over.md')))
        out = self.lanes()
        self.assertIn('== over.md is stale', out)
        h = self.r.tool('lanes.py', '--playbook-hash')[1].strip().splitlines()[-1]
        self.r.write('over.md', f'Matches playbook: {h}\n')
        self.assertNotIn('is stale: the playbook changed', self.lanes())


class Assembly(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('src/app.js', 'let a = 1;\n'); self.r.write('CLAUDE.md', 'rules\n')
        self.r.commit('base', push=True)

    def test_a_partly_merged_branch_is_named(self):
        self.r.git('checkout', '-q', '-b', 'tod/one'); self.r.write('src/one.js', '1\n'); self.r.commit('one a')
        self.r.git('checkout', '-q', '-b', 'tod/two'); self.r.write('src/two.js', '2\n'); self.r.commit('two')
        self.r.git('checkout', '-q', 'tod/one'); self.r.write('src/one.js', '1b\n'); self.r.commit('one b, reviewed')
        for b in ('tod/one', 'tod/two'):
            self.r.git('push', '-q', 'origin', b)
        self.r.git('checkout', '-q', 'main'); self.r.git('fetch', '-q', 'origin')
        rc, out = self.r.tool('assemble_merge.py', 'origin/tod/two', '-m', 'Merge tod/two: two')
        self.assertEqual(rc, 0, out); self.assertIn('PARTIAL BRANCH: tod/one', out)
        rc, out = self.r.tool('assemble_merge.py', 'origin/tod/one', '-m', 'Merge tod/one: one')
        self.assertNotIn('PARTIAL BRANCH', out)

    def test_claude_md_behind_the_working_branch_is_named(self):
        self.r.git('checkout', '-q', '-b', 'tod/one'); self.r.write('src/one.js', '1\n'); self.r.commit('one')
        self.r.git('checkout', '-q', 'main'); self.r.git('checkout', '-q', '-b', 'rel')
        self.r.git('checkout', '-q', 'main'); self.r.write('CLAUDE.md', 'rules\nnew rule\n'); self.r.commit('rule', push=True)
        self.r.git('checkout', '-q', 'rel')
        rc, out = self.r.tool('assemble_merge.py', 'tod/one', '-m', 'Merge tod/one: one')
        self.assertEqual(rc, 0, out); self.assertIn("CLAUDE.md DIFFERS from origin/main's", out)


if __name__ == '__main__':
    unittest.main()
