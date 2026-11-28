import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util


class Lanes(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('package.json', json.dumps({'version': '1.0.0'}))
        self.r.write('src/app.js', 'export function a() { return 1; }\n')
        self.r.write('tests/a.test.js', 'x\n')
        self.head = self.r.commit('v1.0.0: first', push=True)
        self.prod = f'v1.0.0** (main `{self.head[:7]}`'

    def check(self, text, commit_first=False):
        self.r.write('.scratch/HANDOFF.md', text); self.r.git('add', '-A')
        return self.r.tool('lanes.py', '--check-handoff')

    def test_a_true_handoff_passes(self):
        rc, out = self.check(util.handoff(production=self.prod))
        self.assertEqual(rc, 0, out)

    def test_a_wrong_production_hash_or_version_blocks(self):
        rc, out = self.check(util.handoff(production='v1.0.0** (main `1234567`'))
        self.assertEqual(rc, 1); self.assertIn('Production says', out)
        rc, out = self.check(util.handoff(production=f'v9.9.9** (main `{self.head[:7]}`'))
        self.assertEqual(rc, 1); self.assertIn('Production says v9.9.9', out)

    def test_an_old_or_future_stamp_blocks(self):
        self.assertEqual(self.check(util.handoff(when=util.stamp(-3600), production=self.prod))[0], 1)
        rc, out = self.check(util.handoff(when=util.stamp(+600), production=self.prod))
        self.assertEqual(rc, 1); self.assertIn('date -u', out)

    def test_missing_lines_block(self):
        rc, out = self.check('# Handoff\n\nnothing\n')
        self.assertEqual(rc, 1); self.assertIn('Production', out); self.assertIn('Last updated', out)

    def test_if_staged_skips_when_the_handoff_is_not_staged(self):
        self.r.write('.scratch/HANDOFF.md', '# broken\n'); self.r.commit('bad handoff')
        self.r.write('src/app.js', 'export function a() { return 2; }\n'); self.r.git('add', '-A')
        self.assertEqual(self.r.tool('lanes.py', '--check-handoff', '--if-staged')[0], 0)
        self.assertEqual(self.r.tool('lanes.py', '--check-handoff')[0], 1)

    def test_an_unresolvable_ship_branch_is_said(self):
        self.r.git('remote', 'remove', 'origin')
        rc, out = self.check(util.handoff(production=self.prod))
        self.assertEqual(rc, 0); self.assertIn('does not resolve', out)

    def run_lanes(self, lanes='', extra=''):
        self.r.write('.scratch/HANDOFF.md', util.handoff(production=self.prod, lanes=lanes, extra=extra)); self.r.commit('handoff')
        rc, out = self.r.tool('lanes.py')
        self.assertEqual(rc, 0, out); self.assertIn('== before ending the turn', out)
        return out

    def test_idle_lanes_and_child_sessions(self):
        out = self.run_lanes()
        self.assertIn('IDLE LANES: 4 of 4', out); self.assertIn('none in the lane table', out)
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard (x). Your own tripwire.\n')
        row = '| 1 | **FixTod** | `session_ABCDEFGHIJKLMNOPQRSTUVWX` | `tod/fix` from `main` · `.scratch/tod/fixtod-brief.md` | building |'
        out = self.run_lanes(lanes=row)
        self.assertIn('IDLE LANES: 3 of 4', out); self.assertIn('session_ABCDEFGHIJKLMNOPQRSTUVWX', out)
        self.assertNotIn('BRIEF WITHOUT TRIPWIRE', out); self.assertNotIn('BRIEF MISSING', out)

    def test_a_brief_without_a_tripwire_or_missing_is_flagged(self):
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard (x).\n')
        rows = ('| 1 | **FixTod** | - | `tod/fix` from `main` | building |\n'
                '| 2 | **GoneTod** | - | `tod/gone` from `main` | building |')
        out = self.run_lanes(lanes=rows)
        self.assertIn('BRIEF WITHOUT TRIPWIRE: FixTod', out); self.assertIn('BRIEF MISSING: GoneTod', out)

    def test_tier_below_diff(self):
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard (x). Your own tripwire.\n')
        self.r.commit('brief', push=True)
        self.r.git('checkout', '-q', '-b', 'tod/fix')
        self.r.write('tests/a.test.js', 'x\ny\n'); self.r.commit('test change')
        self.r.git('push', '-q', 'origin', 'tod/fix'); self.r.git('checkout', '-q', 'main'); self.r.git('fetch', '-q', 'origin')
        row = '| 1 | **FixTod** | - | `tod/fix` from `main` · brief | building |'
        self.assertIn('TIER BELOW DIFF: FixTod: brief says standard, diff shows tests', self.run_lanes(lanes=row))
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard (x); expect the tests trigger. Your own tripwire.\n')
        self.assertNotIn('TIER BELOW DIFF', self.run_lanes(lanes=row))

    def test_a_promise_with_no_holder_and_a_paused_heartbeat(self):
        out = self.run_lanes(extra='1. The hold is being built unless you say no.\n\n- Heartbeat paused since 10:00 UTC')
        self.assertIn('a promise with no holder', out); self.assertIn('heartbeat paused', out)
        self.assertIn('update_trigger hb-1', out)

    def test_a_repeated_switch_key_and_a_config_problem_are_said(self):
        self.r.write('rig/switches.mjs', "export const SWITCHES = {\n    AB: { what: 'a' },\n    AB: { what: 'b' },\n};\n")
        self.assertIn('SWITCH KEY REPEATED in rig/switches.mjs: AB', self.run_lanes())
        self.r.write('tod.config.json', json.dumps(dict(util.CONFIG, typo_key=1)))
        self.assertIn('CONFIG: typo_key', self.run_lanes())

    def verdict(self, out):
        line = next(l for l in out.splitlines() if l.startswith(('== QUIET: ', '== NOT QUIET: ')))
        return line.split(': ', 1)[1].split('; ') if 'NOT QUIET' in line else []

    def test_the_quiet_verdict(self):
        self.assertEqual(self.verdict(self.run_lanes()), [])
        self.r.write('src/app.js', 'export function a() { return 3; }\n'); self.r.commit('new work')
        rc, out = self.r.tool('lanes.py')
        self.assertTrue(any(r.startswith('1 commit(s) since the handoff was last committed') for r in self.verdict(out)), out)
        self.r.write('src/app.js', 'export function a() { return 4; }\n')
        self.assertIn('1 uncommitted file(s)', self.verdict(self.r.tool('lanes.py')[1]))
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard. tripwire\n')
        row = '| 1 | **FixTod** | `session_ABCDEFGHIJKLMNOPQRSTUVWX` | `tod/fix` from `main` | building |'
        self.assertEqual(self.verdict(self.run_lanes(lanes=row)), ['1 helper row(s) in the lane table'])
        self.assertEqual(self.verdict(self.run_lanes(lanes=row.replace('building', '**Done**'))), [])

    def test_heals_own_commit_and_a_held_gate_branch_stay_quiet(self):
        self.run_lanes()
        self.r.write('.scratch/tod/harness-log.jsonl', '{"kind": "good"}\n')
        self.r.git('add', '-A'); self.r.git('commit', '-q', '--no-verify', '-m', 'Harness self-test ok: the last good state moves to here')
        self.assertEqual(self.verdict(self.r.tool('lanes.py')[1]), [])
        self.r.git('checkout', '-q', '-b', 'tod/gate-1'); self.r.write('src/app.js', 'export function a() { return 9; }\n'); self.r.commit('release')
        self.r.git('push', '-q', 'origin', 'tod/gate-1'); self.r.git('checkout', '-q', 'main'); self.r.git('fetch', '-q', 'origin')
        self.assertTrue(any('tod/gate-1 is ahead of main' in r for r in self.verdict(self.r.tool('lanes.py')[1])))
        text = util.handoff(production=self.prod).replace('## Ready to start', '## Releases\n\n- `tod/gate-1`: held for the owner.\n\n## Ready to start')
        self.r.write('.scratch/HANDOFF.md', text); self.r.commit('handoff')
        self.assertEqual(self.verdict(self.r.tool('lanes.py')[1]), [])

    def test_the_ready_list_ends_where_the_list_ends(self):
        def ready(body):
            text = util.handoff(production=self.prod).replace('## Ready to start\n\n1. Something ready.', '## Ready to start\n\n' + body)
            self.r.write('.scratch/HANDOFF.md', text); self.r.commit('h')
            out = self.r.tool('lanes.py')[1]
            out = out[out.index('== ready to start') + 17:]
            return out[:out.index('\n==')].strip().splitlines()
        self.assertEqual(ready('<!-- a comment\n     over two lines -->\n\n1. First.\n2. Second.'), ['1. First.', '2. Second.'])
        self.assertEqual(ready('1. First.\n\n2. Second,\n   wrapped.\n\n3. Third.'), ['1. First.', '', '2. Second,', '   wrapped.', '', '3. Third.'])
        self.assertEqual(ready('<!-- nothing yet -->'), ['(nothing listed)'])

    def test_a_roadmap_gap_reads_both_table_shapes(self):
        self.r.tool('roadmap_push.py', 'init')
        self.r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard. tripwire\n')
        text = util.handoff(production=self.prod).replace('| Lane | Helper |', '| Child |').replace('|---|---|---|---|---|', '|---|---|---|---|\n| **FixTod** | - | `tod/fix` from `main` | building |')
        self.r.write('.scratch/HANDOFF.md', text); self.r.commit('h')
        self.assertIn('ROADMAP GAP: FixTod', self.r.tool('lanes.py')[1])
        # a helper-like word in the lane column is the lane's label, not the helper
        self.r.tool('roadmap_push.py', 'set', 'p1-1', 'active', 'FixTod')
        out = self.run_lanes(lanes='| SpareTod | **FixTod** | - | `tod/fix` from `main` | building |')
        self.assertNotIn('ROADMAP GAP', out)

    def test_not_quiet_without_a_committed_handoff_or_with_a_job_or_agent(self):
        fresh = util.Repo(); self.addCleanup(fresh.close)
        out = fresh.tool('lanes.py')[1]
        self.assertIn('== NOT QUIET: ', out); self.assertIn('no handoff was read', out); self.assertIn('never been committed', out)
        self.run_lanes()
        import re, subprocess, time
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], cwd=self.r.d)
        self.addCleanup(p.wait); self.addCleanup(p.kill)
        time.sleep(0.3)
        self.assertEqual(self.verdict(self.r.tool('lanes.py')[1]), ['1 heavy local job(s)'])
        p.kill(); p.wait()
        mine = os.path.join(self.r.tmp.name, '.claude', 'projects', re.sub(r'[^A-Za-z0-9]', '-', self.r.d), 's', 'subagents')
        theirs = os.path.join(self.r.tmp.name, '.claude', 'projects', '-another-project', 's', 'subagents')
        for d in (mine, theirs):
            os.makedirs(d)
            with open(os.path.join(d, 'agent-abc.jsonl'), 'w') as f:
                f.write('{}\n')
            with open(os.path.join(d, 'agent-abc.meta.json'), 'w') as f:
                f.write('{"description": "label of ' + ('mine' if d == mine else 'theirs') + '"}')
        out = self.r.tool('lanes.py')[1]
        self.assertEqual(self.verdict(out), ['1 active subagent(s)'])            # another project's agent is not counted
        self.assertIn('label of mine', out); self.assertNotIn('label of theirs', out)   # nor shown
        old = time.time() - 1800
        os.utime(os.path.join(mine, 'agent-abc.jsonl'), (old, old))
        line = next(l for l in self.r.tool('lanes.py')[1].splitlines() if 'QUIET' in l)
        self.assertTrue(line.startswith('== QUIET'), line); self.assertIn('1 subagent transcript(s) idle', line)

    def test_tripwire_rows(self):
        self.r.write('.scratch/tod/tripwire-log.md', '# log\n\n- 2026-01-01T10:00Z FixTod aaaaaaa..bbbbbbb x: 0 leads\n- 2026-01-01 bad row\n- 2999-01-01T10:00Z FixTod future\n')
        out = self.run_lanes()
        self.assertIn('UNREAD ROW', out); self.assertIn('FUTURE ROW', out)

    def test_a_seam_with_no_tripwire_is_flagged_and_a_logged_one_is_not(self):
        self.r.write('.scratch/tod/tripwire-log.md', f'# log\n\n- {util.stamp(-7200).replace(" ", "T")}Z Tod old run\n')
        self.r.commit('log', push=True)
        for name, text in (('one', 'export function a() { return 2; }\n'), ('two', 'export function a() { return 1; }\nexport function b() {}\n')):
            self.r.git('checkout', '-q', '-b', f'tod/{name}', self.head)
            self.r.write('src/app.js', text); self.r.commit(name)
        self.r.git('checkout', '-q', 'main')
        self.r.git('merge', '-q', '--no-ff', '-m', "Merge tod/one: one", 'tod/one')
        self.r.git('merge', '-q', '--no-ff', '-X', 'theirs', '-m', "Merge tod/two: two", 'tod/two')
        self.r.write('package.json', json.dumps({'version': '1.1.0'}))
        ship = self.r.commit('v1.1.0: second', push=True)
        self.prod = f'v1.1.0** (main `{ship[:7]}`'
        out = self.run_lanes()
        self.assertIn('SEAM: v1.1.0 ', out); self.assertIn('has no pre-ship review', out); self.assertIn('tod/one and tod/two in src/app.js', out)
        with open(os.path.join(self.r.d, '.scratch/tod/tripwire-log.md'), 'a') as f:
            f.write(f'- {util.stamp().replace(" ", "T")}Z Tod {self.head[:8]}..{ship[:8]} the seam: 0 leads\n')
        self.assertNotIn('SEAM: ', self.run_lanes())
        # a pre-ship review in the ledger covers it too: its lenses carry the seam question
        self.r.write('.scratch/tod/tripwire-log.md', '# log\n\n- 2026-01-01T00:00Z Tod old run\n')
        self.assertIn('SEAM: ', self.run_lanes())
        self.r.write('.scratch/tod/ledger.md', f'| When | Question | Model | Result |\n|---|---|---|---|\n| {util.stamp()} | pre-ship review of {ship[:8]} | Claude Fable 5.2 | ship |\n')
        self.assertNotIn('SEAM: ', self.run_lanes())

    def test_merge_check_names_a_doc_rolled_back(self):
        self.r.write('docs/a.md', 'one\n'); base = self.r.commit('doc', push=True)
        self.r.git('checkout', '-q', '-b', 'tod/old'); self.r.write('src/app.js', 'export function a() { return 5; }\n'); self.r.commit('side')
        self.r.git('checkout', '-q', 'main'); self.r.write('docs/a.md', 'one\ntwo\n'); self.r.commit('ours')
        self.r.git('merge', '-q', '--no-commit', '--no-ff', 'tod/old')
        self.assertEqual(self.r.tool('lanes.py', '--merge-check')[0], 0)
        self.r.git('checkout', base, '--', 'docs/a.md')       # the merge result loses our line
        rc, out = self.r.tool('lanes.py', '--merge-check')
        self.assertEqual(rc, 1); self.assertIn('rolled back: docs/a.md', out)


if __name__ == '__main__':
    unittest.main()
