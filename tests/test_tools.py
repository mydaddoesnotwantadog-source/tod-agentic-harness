"""brief.py, questions_check.py, prompts_stale.py, switch_defaults.py, assemble_merge.py, roadmap_push.py."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util

REG = "export const SWITCHES = {\n    AA: { what: 'x', off(d) {} },\n    AC: { what: 'y', off(d) {} },\n};\n"


class Brief(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('rig/switches.mjs', REG); self.r.write('.scratch/HANDOFF.md', util.handoff())
        self.r.commit('base', push=True)

    def test_each_kind_prints_the_lines_the_lane_check_reads(self):
        rc, out = self.r.tool('brief.py', 'FixTod', '--kind', 'builder', '--base', 'origin/main', '--stdout')
        self.assertEqual(rc, 0, out)
        for want in ('Tier: standard', 'tripwire', 'Push only to `tod/fix`', 'FixTod ready: tod/fix <hash>, tripwire run: <n> leads, <m> fixed',
                     'FixTod done: tod/fix, .scratch/tod/fixtod-report.md <head hash>, brief <brief commit>', 'CHECKS tier=<t>',
                     'git diff <the brief commit your start prompt named> origin/main -- .scratch/tod/fixtod-brief.md', 'TOD:'):
            self.assertIn(want, out)
        self.assertIn('- Inputs: ', out)                                       # the critical path names its inputs
        self.assertNotIn('- Layout: ', out)
        ui = self.r.tool('brief.py', 'FixTod', '--kind', 'builder', '--path', 'ui', '--base', 'origin/main', '--stdout')[1]
        self.assertIn('- Layout: ', ui); self.assertIn("- What's drawn: ", ui); self.assertNotIn('- Inputs: ', ui)
        checks = out[out.index('## Checks'):out.index('## Report')]
        self.assertNotRegex(checks, r'20\d\d-\d\d-\d\d')                        # one imperative line each, no dated anecdotes
        self.assertEqual(checks.count('fails on `origin/main`'), 1)             # said once
        self.assertLess(max(len(l) for l in checks.splitlines()), 420)
        self.assertIn('Tier: the fast path, flip', self.r.tool('brief.py', 'FlipTod', '--kind', 'builder', '--base', 'origin/main', '--tier', 'fast', '--shape', 'flip', '--stdout')[1])
        self.assertIn('This is harness only: ', self.r.tool('brief.py', 'ToolTod', '--kind', 'harness', '--stdout')[1])
        self.assertIn('Docs only: ', self.r.tool('brief.py', 'DocTod', '--kind', 'docs', '--stdout')[1])
        self.assertIn('Measure only: ', self.r.tool('brief.py', 'SizeTod', '--kind', 'measure', '--stdout')[1])
        rc, out = self.r.tool('brief.py', 'GateTod7', '--kind', 'gate', '--branch', 'tod/gate-7', '--old', 'abc1234', '--on', 'AA', '--stdout')
        self.assertEqual(rc, 0, out); self.assertIn('SWITCHES_OFF=AA', out); self.assertIn('GateTod7 <hash>: PASS', out)

    def test_bad_arguments_are_refused(self):
        bad = (['fix', '--kind', 'builder', '--base', 'x'], ['FixTod', '--kind', 'builder'],
               ['FixTod', '--kind', 'docs', '--tier', 'fast', '--shape', 'flip'],
               ['GateTod7', '--kind', 'gate', '--branch', 'tod/gate-7', '--old', 'x', '--on', 'ZZ'])
        for args in bad:
            self.assertNotEqual(self.r.tool('brief.py', *args, '--stdout')[0], 0, args)

    def test_a_switch_key_is_reserved_once(self):
        rc, out = self.r.tool('brief.py', 'OneTod', '--kind', 'builder', '--base', 'origin/main', '--switch')
        self.assertEqual(rc, 0, out); self.assertIn('Switch key AB', self.r.read('.scratch/tod/onetod-brief.md'))   # AA and AC are the registry's
        self.r.tool('brief.py', 'TwoTod', '--kind', 'builder', '--base', 'origin/main', '--switch')
        self.assertIn('Switch key AD', self.r.read('.scratch/tod/twotod-brief.md'))
        self.assertEqual(sorted(json.loads(self.r.read('.scratch/tod/switch-reservations.json'))), ['AB', 'AD'])
        self.assertNotEqual(self.r.tool('brief.py', 'OneTod', '--kind', 'builder', '--base', 'origin/main')[0], 0)   # no overwrite

    def test_the_start_prompt_has_one_wording_for_waiting(self):
        self.r.tool('brief.py', 'DocTod', '--kind', 'docs', '--parent', 'session_ABCDEFGHIJKLMNOPQRSTUVWX')
        self.r.write('.scratch/tod/doctod-brief.md', self.r.read('.scratch/tod/doctod-brief.md').replace('TOD:', 'Done:'))
        self.r.commit('filled', push=True)
        rc, out = self.r.tool('brief.py', 'DocTod', '--start')
        self.assertNotEqual(rc, 0); self.assertIn('--parent', out)               # no coordinating session id: refused, not a placeholder
        out = self.r.tool('brief.py', 'DocTod', '--start', '--parent', 'session_ABCDEFGHIJKLMNOPQRSTUVWX')[1]
        self.assertIn('poll for `^RC `', out); self.assertNotIn('foreground', out); self.assertIn('session_ABCDEFGHIJKLMNOPQRSTUVWX', out)

    def test_start_needs_a_pushed_filled_brief(self):
        self.r.write('.scratch/tod/tod-session.txt', 'session_ABCDEFGHIJKLMNOPQRSTUVWX\n')
        self.r.tool('brief.py', 'DocTod', '--kind', 'docs')
        self.assertNotEqual(self.r.tool('brief.py', 'DocTod', '--start')[0], 0)            # not pushed
        self.r.commit('brief', push=True)
        rc, out = self.r.tool('brief.py', 'DocTod', '--start')
        self.assertNotEqual(rc, 0); self.assertIn('unfilled', out)                          # TOD: lines left
        self.r.write('.scratch/tod/doctod-brief.md', self.r.read('.scratch/tod/doctod-brief.md').replace('TOD:', 'Done:'))
        h = self.r.commit('filled', push=True)
        rc, out = self.r.tool('brief.py', 'DocTod', '--start')
        self.assertEqual(rc, 0, out); self.assertIn(f'commit {h[:7]}', out); self.assertIn('origin/main', out)

    def test_start_refuses_a_brief_written_without_the_session_id(self):
        rc, out = self.r.tool('brief.py', 'DocTod', '--kind', 'docs')                     # no --parent, no session file
        self.assertEqual(rc, 0, out); self.assertIn('NOTE: no coordinating session id', out)
        self.r.write('.scratch/tod/doctod-brief.md', self.r.read('.scratch/tod/doctod-brief.md').replace('TOD:', 'Done:'))
        self.r.commit('filled', push=True)
        self.r.write('.scratch/tod/tod-session.txt', 'session_ABCDEFGHIJKLMNOPQRSTUVWX\n')   # the id found only after the brief was pushed
        rc, out = self.r.tool('brief.py', 'DocTod', '--start')
        self.assertNotEqual(rc, 0); self.assertIn("still says <the coordinating session's id>", out)
        self.assertNotIn('usage:', out)                                                     # the reason alone, no usage block

    def test_project_wording_comes_from_the_config(self):
        cfg = dict(util.CONFIG, brief={'second_vendor_cli': 'othercli', 'checks': {'builder': ['Run the widget check.']}})
        self.r.write('tod.config.json', json.dumps(cfg))
        out = self.r.tool('brief.py', 'FixTod', '--kind', 'builder', '--base', 'origin/main', '--stdout')[1]
        self.assertIn('Never run `othercli`', out); self.assertIn('- Run the widget check.', out)


class Questions(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(); self.addCleanup(self.r.close)

    def q(self, text):
        self.r.write('.scratch/tod/owner-questions.md', text)
        return self.r.tool('questions_check.py')

    def test_a_number_needs_a_check(self):
        rc, out = self.q('**1. Shorter warnings?** Today 40 of 90 are late.\n')
        self.assertEqual(rc, 1); self.assertIn('OWNER QUESTION WITHOUT A CHECK: 1', out)
        self.assertEqual(self.q('**1. Shorter warnings?** Today 40 of 90 are late (checked by ProbeTod).\n')[0], 0)
        self.assertEqual(self.q('**1. Shorter warnings?** Today 40 of 90 are late; numbers unchecked.\n')[0], 0)
        self.assertEqual(self.q('**1. Shorter warnings?** Today 40 of 90 are late.\n\n**Answered 2026-01-01:** yes.\n')[0], 0)
        self.assertEqual(self.q('**1. Shorter warnings?** On `v2` since 2026-01-01.\n')[0], 0)

    def test_a_split_that_does_not_add_up(self):
        rc, out = self.q('**2. Which?** There are 10 cases (4 early, 5 late), numbers unchecked.\n')
        self.assertEqual(rc, 1); self.assertIn("SPLIT DOESN'T ADD UP: 2: 10 written", out)
        self.assertEqual(self.q('**2. Which?** There are 10 cases (4 early, 6 late), numbers unchecked.\n')[0], 0)

    def test_status_reads_the_digest(self):
        self.r.write('.scratch/tod/owner-digest.md', '**Answered 2026-01-02:** R1: yes.\n\n- **R2** open thing\n')
        out = self.r.tool('questions_check.py', '--status', 'R1', 'R2', 'R3')[1]
        self.assertIn('R1: answered', out); self.assertIn('R2: open', out); self.assertIn('R3: not in the digest', out)


PROMPT = '''# Review 1

## 1. Branches

| `tod/fix` | `{head}` | the fix |

## 3. Code

### 3.1 `src/app.js`

```js
export function a() {{
    return 1;
}}
```

## 4. Questions
'''


class Prompts(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('src/app.js', 'export function a() {\n    return 1;\n}\n')
        self.r.commit('base', push=True)
        self.r.git('checkout', '-q', '-b', 'tod/fix'); self.r.write('src/b.js', '1\n'); self.head = self.r.commit('fix')
        self.r.git('push', '-q', 'origin', 'tod/fix'); self.r.git('checkout', '-q', 'main'); self.r.git('fetch', '-q', 'origin')

    def stale(self, *args):
        return self.r.tool('prompts_stale.py', *args)[1]

    def test_no_folder_is_silent_and_no_list_is_said(self):
        self.assertEqual(self.stale().strip(), '')
        self.r.write('.scratch/tod/review-prompts/r1.md', PROMPT.format(head=self.head[:8]))
        self.assertIn('REVIEW PROMPT CHECK BLIND', self.stale())

    def test_fresh_then_stale_by_code_branch_and_age(self):
        self.r.write('.scratch/tod/review-prompts/r1.md', PROMPT.format(head=self.head[:8]))
        self.r.write('.scratch/tod/review-prompts/open.txt', '# open\nr1\nr9\n')
        out = self.stale()
        self.assertNotIn('REVIEW PROMPT STALE', out); self.assertIn('REVIEW PROMPT MISSING: r9', out)
        self.assertIn('built', self.stale('--days', '0'))                                   # age
        self.r.write('.scratch/tod/review-prompts/r2.md', PROMPT.format(head=self.head[:8]).replace('| `tod/fix`', '| tod/fix'))   # names no branch
        self.r.write('.scratch/tod/review-prompts/open.txt', 'r1\nr2\n')
        self.r.write('src/app.js', 'export function a() {\n    return 2;\n}\n'); self.r.commit('moved', push=True)
        out = self.stale()
        self.assertIn('REVIEW PROMPT STALE: r2: code no longer on the ship branch or its branch: src/app.js', out)
        self.assertNotIn('REVIEW PROMPT STALE: r1', out)                                    # its branch still holds the code
        self.r.git('checkout', '-q', 'tod/fix'); self.r.write('src/b.js', '2\n'); self.r.commit('more')
        self.r.git('push', '-q', 'origin', 'tod/fix'); self.r.git('checkout', '-q', 'main'); self.r.git('fetch', '-q', 'origin')
        self.assertIn('tod/fix moved', self.stale())


class SwitchDefaults(unittest.TestCase):
    def test_changed_defaults_against_a_plan(self):
        r = util.Repo(); self.addCleanup(r.close)
        r.write('src/config.js', 'export const C = {\n    fast: false, // fast: true\n    slow: true,\n};\n'); r.write('src/live.js', 'const L = { tight: false };\n')
        old = r.commit('old')
        r.write('src/config.js', 'export const C = {\n    fast: true,\n    slow: true,\n};\n'); r.write('src/live.js', 'const L = { tight: true };\n')
        new = r.commit('new')
        rc, out = r.tool('switch_defaults.py', old, new, r.d)
        self.assertEqual(rc, 0, out); self.assertIn('2 changed', out); self.assertIn('fast: false -> true', out)
        self.assertEqual(r.tool('switch_defaults.py', old, new, r.d, '--plan', 'fast=true,tight=true')[0], 0)
        rc, out = r.tool('switch_defaults.py', old, new, r.d, '--plan', 'fast=true')
        self.assertEqual(rc, 1); self.assertIn('tight: changed', out)
        self.assertEqual(r.tool('switch_defaults.py', old, new, r.d, '--plan', 'fast=false,tight=true')[0], 1)

    def test_no_switch_files_is_said(self):
        r = util.Repo(config={}); self.addCleanup(r.close)
        r.write('a', '1\n'); h = r.commit('a')
        rc, out = r.tool('switch_defaults.py', h, h, r.d)
        self.assertEqual(rc, 2); self.assertIn('no switch files', out)


class Assemble(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('.scratch/tod/tripwire-log.md', '# log\n\n'); self.r.write('src/app.js', 'let a = 1;\n'); self.r.write('rig/switches.mjs', REG)
        self.r.commit('base', push=True)

    def branch(self, name, files):
        self.r.git('checkout', '-q', '-b', name, 'main')
        for f, t in files.items():
            self.r.write(f, t)
        self.r.commit(name); self.r.git('push', '-q', 'origin', name); self.r.git('checkout', '-q', 'main')

    def test_log_conflicts_are_unioned_and_a_code_conflict_stops(self):
        self.branch('tod/one', {'.scratch/tod/tripwire-log.md': '# log\n\n- row one\n', 'src/one.js': '1\n'})
        self.r.write('.scratch/tod/tripwire-log.md', '# log\n\n- row main\n'); self.r.commit('main row')
        rc, out = self.r.tool('assemble_merge.py', 'tod/one', '-m', 'Merge tod/one: one')
        self.assertEqual(rc, 0, out); self.assertIn('union of both sides', out)
        log = self.r.read('.scratch/tod/tripwire-log.md')
        self.assertIn('- row one', log); self.assertIn('- row main', log); self.assertNotIn('<<<<', log)
        self.branch('tod/two', {'src/app.js': 'let a = 2;\n'})
        self.r.write('src/app.js', 'let a = 3;\n'); self.r.commit('main change')
        rc, out = self.r.tool('assemble_merge.py', 'origin/tod/two', '-m', 'Merge tod/two: two')
        self.assertEqual(rc, 1); self.assertIn('UNRESOLVED', out); self.assertIn('src/app.js', out)
        self.r.git('merge', '--abort')

    def test_a_registry_key_missing_from_the_working_branch_is_named(self):
        self.branch('tod/stamp', {'.scratch/tod/stamptod-report.md': 'Registry text: `ZQ: { what: "new rule" }`\n', 'src/stamp.js': '1\n'})
        rc, out = self.r.tool('assemble_merge.py', 'tod/stamp', '-m', 'Merge tod/stamp: stamp')
        self.assertEqual(rc, 0, out); self.assertIn('REGISTRY MISSING: ZQ', out)

    def test_a_trailer_is_required_when_the_project_has_one(self):
        self.r.write('tod.config.json', json.dumps(dict(util.CONFIG, commit_trailer='Co-Authored-By: X <x@example.invalid>'))); self.r.commit('cfg')
        self.branch('tod/one', {'src/one.js': '1\n'})
        rc, out = self.r.tool('assemble_merge.py', 'tod/one', '-m', 'Merge tod/one: one')
        self.assertNotEqual(rc, 0); self.assertIn('no trailers', out)
        self.assertEqual(self.r.git('rev-parse', '-q', '--verify', 'MERGE_HEAD', check=False), '')


class Roadmap(unittest.TestCase):
    def test_init_set_add_and_the_lane_checks_reading(self):
        r = util.Repo(); self.addCleanup(r.close)
        self.assertNotEqual(r.tool('roadmap_push.py', 'stats')[0], 0)
        self.assertEqual(r.tool('roadmap_push.py', 'init')[0], 0)
        self.assertEqual(r.tool('roadmap_push.py', 'add', 'p1-1', 'p1-2', 'todo', 'Second', 'detail')[0], 0)
        self.assertEqual(r.tool('roadmap_push.py', 'set', 'p1-1', 'checking', 'NobodyTod')[0], 0)
        self.assertIn('"checking": 1', r.tool('roadmap_push.py', 'stats')[1])
        r.write('.scratch/HANDOFF.md', util.handoff()); r.commit('x')
        out = r.tool('lanes.py')[1]
        self.assertIn('ROADMAP STEP STUCK (1)', out); self.assertIn('the roadmap has 1 todo steps', out)
        r.write('.scratch/tod/roadmap.json', json.dumps(json.loads(r.read('.scratch/tod/roadmap.json')), indent=4))
        self.assertIn('ROADMAP REFLOWED', r.tool('lanes.py')[1])
        r.tool('roadmap_push.py', 'resave')
        self.assertNotIn('ROADMAP REFLOWED', r.tool('lanes.py')[1])


if __name__ == '__main__':
    unittest.main()
