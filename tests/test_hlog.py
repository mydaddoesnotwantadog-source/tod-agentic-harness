import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util


class Hlog(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(); self.addCleanup(self.r.close)
        self.r.write('CLAUDE.md', 'rules\n'); self.r.write('docs/a.md', 'a\n'); self.r.write('core/tool.py', 'x = 1\n')
        self.r.write('src/app.js', 'let a = 1;\n')
        self.r.commit('base')

    def staged(self):
        return self.r.tool('hlog.py', 'check-staged')

    def test_an_ordinary_change_passes(self):
        self.r.write('src/app.js', 'let a = 2;\n'); self.r.git('add', '-A')
        self.assertEqual(self.staged()[0], 0)

    def test_an_unlogged_harness_change_is_refused(self):
        self.r.write('docs/a.md', 'b\n'); self.r.git('add', '-A')
        rc, out = self.staged()
        self.assertEqual(rc, 1); self.assertIn('docs/a.md: no new entry', out)

    def test_a_logged_change_passes_and_the_entry_holds_the_base(self):
        rc, out = self.r.tool('hlog.py', 'begin', 'why', 'docs/a.md')
        self.assertEqual(rc, 0, out)
        self.r.write('docs/a.md', 'b\n'); self.r.git('add', '-A')
        self.assertEqual(self.staged()[0], 0)
        e = json.loads(self.r.read('.scratch/tod/harness-log.jsonl').splitlines()[-1])
        self.assertEqual(e['paths'], ['docs/a.md']); self.assertEqual(e['base'], self.r.git('rev-parse', 'HEAD'))

    def test_an_entry_for_another_path_does_not_cover(self):
        self.r.tool('hlog.py', 'begin', 'why', 'CLAUDE.md')
        self.r.write('docs/a.md', 'b\n'); self.r.git('add', '-A')
        self.assertEqual(self.staged()[0], 1)

    def test_the_core_needs_the_owner(self):
        rc, out = self.r.tool('hlog.py', 'begin', 'why', 'core/tool.py')
        self.assertNotEqual(rc, 0); self.assertIn('core harness', out)
        rc, out = self.r.tool('hlog.py', 'begin', 'why', 'core/tool.py', '--owner', 'yes, do it')
        self.assertEqual(rc, 0, out)
        self.r.write('core/tool.py', 'x = 2\n'); self.r.git('add', '-A')
        self.assertEqual(self.staged()[0], 0)

    def test_a_non_harness_path_and_an_option_are_refused(self):
        self.assertNotEqual(self.r.tool('hlog.py', 'begin', 'why', 'src/app.js')[0], 0)
        self.assertNotEqual(self.r.tool('hlog.py', 'begin', 'why', '--help')[0], 0)

    def test_a_broken_harness_tool_is_refused_even_when_logged(self):
        self.r.tool('hlog.py', 'begin', 'why', 'docs/')
        self.r.write('docs/tool.py', 'def broken(:\n'); self.r.git('add', '-A')
        rc, out = self.staged()
        self.assertEqual(rc, 1); self.assertIn('broken', out)

    def test_undo_restores_the_paths_and_commits(self):
        rc, out = self.r.tool('hlog.py', 'begin', 'why', 'docs/a.md')
        eid = out.split('#')[1].split()[0]
        self.r.write('docs/a.md', 'b\n'); self.r.commit('change')
        rc, out = self.r.tool('hlog.py', 'undo', eid, 'test')
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.r.read('docs/a.md'), 'a\n')
        self.assertIn('Harness undo', self.r.git('log', '-1', '--format=%s'))


if __name__ == '__main__':
    unittest.main()
