import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util

REG = "export const SWITCHES = {\n    AB: { what: 'x', off(d) { d.cfg.fast = false; } },\n    CD: { what: 'y', off(d) { d._pick = () => 0; d.live.L.tight = false; } },\n};\n"
BASE = {
    'rig/switches.mjs': REG,
    'src/config.js': "export const CONFIG = {\n    drive: {\n        fast: false,\n        slow: true,\n    },\n};\n",
    'src/live.js': "export const LIVE = { tight: false, gap: 3 };\nexport function pick(x) {\n    if (!x) return 0;\n    return x + 1;\n}\nfunction dead() {\n    return 1;\n}\n",
    'src/a.js': "import { pick } from './live.js';\nexport function a() { return pick(1); }\n",
    'src/b.js': "import { pick } from './live.js';\nexport function b() { return pick(2); }\n",
    'src/ui/dash.js': "export function draw(el) { el.textContent = 'x'; }\n",
    'style.css': ".dash { color: red; }\n.btn { padding: 4px; }\n",
    'tests/a.test.js': "test('a', () => {});\n",
    'README.md': 'hello\n',
}


class Tier(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(); self.addCleanup(self.r.close)
        for f, t in BASE.items():
            self.r.write(f, t)
        self.base = self.r.commit('base')

    def tier(self, changes, config=None):
        if config is not None:
            self.r.write('tod.config.json', json.dumps(config))
        for f, t in changes.items():
            if t is None:
                os.remove(os.path.join(self.r.d, f))
            else:
                self.r.write(f, t)
        self.r.commit('change')
        rc, out = self.r.tool('tier.py', self.base, 'HEAD', '--json', '--repo', self.r.d)
        self.assertEqual(rc, 0, out)
        return json.loads(out[out.index('{'):])

    def test_docs_only_is_none(self):
        self.assertTrue(self.tier({'README.md': 'hello again\n'})['tier'].startswith('none'))

    def test_a_plain_app_change_is_standard(self):
        res = self.tier({'src/a.js': BASE['src/a.js'].replace('pick(1)', 'pick(1) + 0')})
        self.assertEqual(res['tier'], 'standard', res)

    def test_reach_fires_for_a_function_with_two_entry_points(self):
        res = self.tier({'src/live.js': BASE['src/live.js'].replace('return x + 1;', 'return x + 2;')})
        self.assertIn('reach', res['triggers'], res)
        self.assertTrue(any('src/a.js' in w and 'src/b.js' in w for w in res['fires']['reach']))

    def test_layout_and_drawn_fire_for_css(self):
        res = self.tier({'style.css': BASE['style.css'].replace('red', 'blue')})
        self.assertIn('layout', res['triggers']); self.assertIn("what's drawn", res['triggers'])
        self.assertTrue(any('main screen' in l for l in res['leads']), res['leads'])   # .dash is the main screen

    def test_layout_fires_for_a_layout_folder_and_for_size_code_elsewhere(self):
        self.assertIn('layout', self.tier({'src/ui/dash.js': BASE['src/ui/dash.js'].replace("'x'", "'y'")})['triggers'])
        res = self.tier({'src/a.js': BASE['src/a.js'] + 'export function w(e) { return e.getBoundingClientRect().width; }\n'})
        self.assertIn('layout', res['triggers'])

    def test_tests_trigger(self):
        res = self.tier({'tests/a.test.js': BASE['tests/a.test.js'] + "test('b', () => {});\n"})
        self.assertEqual(res['triggers'], ['tests'])

    def test_a_flip_in_the_settings_file_is_a_fast_candidate(self):
        res = self.tier({'src/config.js': BASE['src/config.js'].replace('fast: false', 'fast: true')})
        self.assertEqual(res['shape'], 'flip'); self.assertTrue(res['tier'].startswith('fast flip'), res)
        self.assertIn('switch', res['fires'])

    def test_a_flip_in_a_modules_table_is_a_switch(self):
        res = self.tier({'src/live.js': BASE['src/live.js'].replace('tight: false', 'tight: true')})
        self.assertEqual(res['shape'], 'flip', res); self.assertIn('switch', res['fires'])

    def test_a_new_boolean_setting_is_a_switch_and_not_a_flip(self):
        res = self.tier({'src/config.js': BASE['src/config.js'].replace('slow: true,', 'slow: true,\n        brandNew: true,')})
        self.assertIn('switch', res['triggers'], res); self.assertIsNone(res['shape'])

    def test_dead_code_removed_is_a_removal_but_a_guard_is_not(self):
        res = self.tier({'src/live.js': BASE['src/live.js'].replace('function dead() {\n    return 1;\n}\n', '')})
        self.assertEqual(res['shape'], 'removal', res)

    def test_removing_a_guard_is_not_a_removal(self):
        res = self.tier({'src/live.js': BASE['src/live.js'].replace('    if (!x) return 0;\n', '')})
        self.assertIsNone(res['shape']); self.assertIn('guard', res['not_shape'] or '')

    def test_app_files_come_from_the_config(self):
        cfg = dict(util.CONFIG, app_files=['lib/'])
        res = self.tier({'src/a.js': BASE['src/a.js'] + '// x\n'}, config=cfg)
        self.assertEqual(res['app_files'], []); self.assertTrue(res['tier'].startswith('none'))

    def test_a_stamp_line_is_never_a_change(self):
        cfg = dict(util.CONFIG, tier=dict(util.CONFIG['tier'], stamp={'file': 'src/build.js', 'line': "^export const BUILD = '"}))
        self.r.write('src/build.js', "export const BUILD = 'v1';\nexport const x = 1;\n"); self.r.write('tod.config.json', json.dumps(cfg))
        self.base = self.r.commit('stamp base')
        res = self.tier({'src/build.js': "export const BUILD = 'v2';\nexport const x = 1;\n"})
        self.assertEqual(res['app_files'], [])
        res = self.tier({'src/build.js': "export const BUILD = 'v3';\nexport const x = 2;\n"})
        self.assertEqual(res['app_files'], ['src/build.js'])

    def test_text_output_names_a_missing_config(self):
        os.remove(os.path.join(self.r.d, 'tod.config.json')); self.r.commit('no config')
        rc, out = self.r.tool('tier.py', self.base, 'HEAD', '--repo', self.r.d)
        self.assertEqual(rc, 0); self.assertIn('no tod.config.json', out)

    def test_an_unknown_ref_is_an_error(self):
        rc, out = self.r.tool('tier.py', 'nope', 'HEAD', '--repo', self.r.d)
        self.assertEqual(rc, 2)


if __name__ == '__main__':
    unittest.main()
