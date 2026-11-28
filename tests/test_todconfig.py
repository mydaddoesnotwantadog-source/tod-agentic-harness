import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util
sys.path.insert(0, util.HARNESS)
import todconfig


class Config(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(config=False); self.addCleanup(self.r.close)

    def test_defaults_without_a_file(self):
        c = todconfig.load(self.r.d)
        self.assertEqual(c['working_branch'], 'main')
        self.assertEqual(c.rel('tripwire_log'), '.scratch/tod/tripwire-log.md')
        self.assertEqual(c.ref('ship_branch'), 'origin/main')
        self.assertEqual(c.problems, ())

    def test_values_and_derived_paths_follow_the_file(self):
        self.r.write('tod.config.json', json.dumps({'scratch': 'notes/tod/', 'working_branch': 'dev', 'remote': 'up',
                                                    'tier': {'registry': 'rig/s.mjs'}, 'helper_suffix': 'Bot'}))
        c = todconfig.load(self.r.d)
        self.assertEqual(c.rel('harness_log'), 'notes/tod/harness-log.jsonl')
        self.assertEqual(c.ref('working_branch'), 'up/dev')
        self.assertEqual(c['tier']['registry'], 'rig/s.mjs')
        self.assertEqual(c['tier']['tests'], 'tests/')          # a nested key the file leaves out keeps its default
        self.assertRegex('FixBot2', '^' + c.helper_re() + '$')

    def test_an_unknown_key_and_a_wrong_type_are_named(self):
        self.r.write('tod.config.json', json.dumps({'workin_branch': 'dev', 'builder_lanes': 'four', 'tier': {'regstry': 'x'}}))
        c = todconfig.load(self.r.d)
        text = ' | '.join(c.problems)
        self.assertIn('workin_branch', text); self.assertIn('tier.regstry', text); self.assertIn('builder_lanes', text)
        self.assertEqual(c['builder_lanes'], 4)                  # the default stands in for the wrong type
        rc, out = self.r.tool('todconfig.py', '--check')
        self.assertEqual(rc, 1); self.assertIn('workin_branch', out)

    def test_a_wrong_type_under_an_object_or_a_null_default_is_named(self):
        for conf, word in (({'version': '1.2.3'}, 'version'), ({'lockfile': 'x.lock'}, 'lockfile'), ({'heartbeat': 5}, 'heartbeat'),
                           ({'tier': []}, 'tier'), ({'harness': {'logged': 'docs/'}}, 'harness.logged'),
                           ({'tier': {'registry': 5}}, 'tier.registry'), ({'tier': {'stamp': {'file': 'src/build.js'}}}, 'tier.stamp'),
                           ({'app_files': [1]}, 'app_files'), ({'commands': None}, 'commands')):
            self.r.write('tod.config.json', json.dumps(conf))
            c = todconfig.load(self.r.d)
            self.assertTrue(any(p.startswith(word + ':') for p in c.problems), (conf, c.problems))
            self.r.write('.scratch/HANDOFF.md', util.handoff()); self.r.commit('h')
            rc, out = self.r.tool('lanes.py')                      # the default stands in: no crash downstream
            self.assertEqual(rc, 0, out); self.assertIn('== CONFIG: ' + word, out)
        self.r.write('tod.config.json', json.dumps({'version': None, 'lockfile': None}))
        self.assertEqual(todconfig.load(self.r.d).problems, ())

    def test_a_broken_file_is_a_problem_not_silence(self):
        self.r.write('tod.config.json', '{"working_branch": ')
        c = todconfig.load(self.r.d)
        self.assertTrue(c.problems); self.assertEqual(c['working_branch'], 'main')

    def test_underscore_keys_are_comments(self):
        self.r.write('tod.config.json', json.dumps({'_': 'a note', '_why': 'x'}))
        self.assertEqual(todconfig.load(self.r.d).problems, ())

    def test_match(self):
        m = todconfig.match
        self.assertTrue(m('src/a/b.js', ['src/'])); self.assertFalse(m('srcs/a.js', ['src/']))
        self.assertTrue(m('index.html', ['index.html'])); self.assertFalse(m('x/index.html', ['index.html']))
        self.assertTrue(m('app/x.css', ['app/*.css'])); self.assertFalse(m('app/x.js', ['app/*.css']))

    def test_the_example_config_has_no_problem(self):
        with open(os.path.join(util.HOME, 'tod.config.example.json')) as f:
            self.r.write('tod.config.json', f.read())
        self.assertEqual(todconfig.load(self.r.d).problems, ())

    def test_every_key_is_documented(self):
        with open(os.path.join(util.HOME, 'docs', 'config.md'), encoding='utf-8') as f:
            doc = f.read()
        keys = list(todconfig.DEFAULTS) + [k for sec in ('tier', 'brief', 'red_team', 'harness') for k in todconfig.DEFAULTS[sec]]
        self.assertEqual([k for k in keys if f'`{k}`' not in doc], [])

    def test_harness_paths_default_to_tods_folder_and_follow_install(self):
        c = todconfig.load(self.r.d, install='vendor/tod')
        h = c.harness_paths()
        self.assertIn('vendor/tod/tools/harness/', h['core']); self.assertIn('tod.config.json', h['core'])
        self.assertIn('vendor/tod/', h['logged']); self.assertIn('CLAUDE.md', h['logged']); self.assertIn('TOD.md', h['logged'])
        own = todconfig.load(self.r.d, install='').harness_paths()
        self.assertIn('tools/', own['logged']); self.assertIn('AGENTS.md', own['logged']); self.assertIn('tools/harness/', own['core'])


if __name__ == '__main__':
    unittest.main()
