"""The fix round after the five-lens review: adopt.py in real repositories, the Production line on one branch, a base only
on the remote, a side-branch prefix with no slash, tally.py, tod_event.py, a re-gate and a split gate."""
import json, os, subprocess, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util

ADOPT = os.path.join(util.HOME, 'tools', 'adopt.py')
SESSION = 'session_ABCDEFGHIJKLMNOPQRSTUVWX'


def adopt(repo, *args):
    env = {k: v for k, v in os.environ.items() if k != 'TOD_REPO'}
    r = subprocess.run([sys.executable, ADOPT, repo.d, *args], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


class Adopt(unittest.TestCase):
    def repo(self, branch='main', remote=True, version='1.4.2'):
        r = util.Repo(config=False, bare_remote=remote); self.addCleanup(r.close)
        if branch != 'main':
            r.git('checkout', '-q', '-b', branch)
        r.write('package.json', json.dumps({'version': version})); r.write('src/app.js', 'let a = 1;\n')
        r.write('.env', 'SECRET=1\n')                                       # untracked, and must stay so
        r.git('add', 'package.json', 'src'); r.git('commit', '-q', '-m', 'app')
        if remote:
            r.git('push', '-q', 'origin', branch); r.git('fetch', '-q', 'origin')
        return r

    def commit_line(self, out):
        return next(l.strip() for l in out.splitlines() if l.strip().startswith('git add '))

    def test_a_versioned_repo_with_a_remote_commits_through_the_hook(self):
        r = self.repo()
        rc, out = adopt(r)
        self.assertEqual(rc, 0, out)
        self.assertIn(f'Production: v1.4.2** (main `{r.git("rev-parse", "--short", "origin/main")}`', r.read('.scratch/HANDOFF.md'))
        line = self.commit_line(out)
        self.assertNotIn('-A', line)
        p = subprocess.run(line, shell=True, cwd=r.d, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)               # the real hook let it through
        self.assertNotIn('.env', r.git('ls-files'))                          # nothing else went with it
        self.assertEqual(r.git('status', '--porcelain'), '?? .env')
        self.assertTrue(os.path.exists(os.path.join(r.d, '.scratch/tod/gate-standing.md')))

    def test_the_default_branch_is_read_not_assumed(self):
        r = self.repo(branch='master')
        rc, out = adopt(r)
        conf = json.loads(r.read('tod.config.json'))
        self.assertEqual((conf['working_branch'], conf['ship_branch']), ('master', 'master'))
        self.assertIn('working_branch and ship_branch: master', out)
        self.assertIn('(master `', r.read('.scratch/HANDOFF.md'))

    def test_existing_hooks_are_not_silently_turned_off(self):
        r = self.repo(remote=False)
        hook = os.path.join(r.d, '.git', 'hooks', 'pre-commit')
        with open(hook, 'w') as f:
            f.write('#!/bin/sh\necho EXISTING HOOK RAN\n')
        os.chmod(hook, 0o755)
        rc, out = adopt(r)
        self.assertIn('hook   NOT installed: 1 hook(s) in .git/hooks (pre-commit)', out); self.assertIn('call tod/tools/hooks/pre-commit', out)
        self.assertEqual(r.git('config', '--get', 'core.hooksPath', check=False), '')
        r.git('add', 'tod', 'tod.config.json', 'CLAUDE.md', 'TOD.md', '.scratch', '.gitattributes'); r.git('commit', '-q', '--no-verify', '-m', 'adopt')
        env = {k: v for k, v in os.environ.items() if k != 'TOD_REPO'}
        st = subprocess.run([sys.executable, 'tod/tools/harness/selftest.py'], cwd=r.d, capture_output=True, text=True, env=dict(env, TOD_SELFTEST='1'))
        self.assertIn('FAIL hook', st.stdout); self.assertIn('not installed in this checkout', st.stdout)
        ln = subprocess.run([sys.executable, 'tod/tools/tod/lanes.py'], cwd=r.d, capture_output=True, text=True, env=env)
        self.assertIn('== HOOK NOT INSTALLED in this checkout', ln.stdout)
        with open(hook, 'a') as f:
            f.write('sh tod/tools/hooks/pre-commit || exit 1\n')              # chained by hand, as the message says
        st = subprocess.run([sys.executable, 'tod/tools/harness/selftest.py'], cwd=r.d, capture_output=True, text=True, env=dict(env, TOD_SELFTEST='1'))
        self.assertIn('ok   hook', st.stdout)

    def test_an_existing_claude_md_keeps_its_text_and_gets_the_missing_sections_appended(self):
        r = self.repo(remote=False)
        r.write('CLAUDE.md', '# Mine\n\n## How to work\n\nMy way.\n'); r.commit('mine')
        rc, out = adopt(r)
        md = r.read('CLAUDE.md')
        self.assertTrue(md.startswith('# Mine\n\n## How to work\n\nMy way.\n\n## Helpers\n'), md[:120])   # every line kept, appended after
        self.assertEqual(md.count('## How to work'), 1)                                      # a section it has is not added again
        self.assertIn('## Verification tiers', md); self.assertNotIn('## Issue tracker', md)  # only the rule sections
        self.assertNotIn('<tod>', md)
        self.assertIn('merged CLAUDE.md: appended ## Helpers, ## Verification tiers', out)
        self.assertEqual(adopt(r)[1].count('merged'), 0)                                      # a second run adds nothing

    def test_a_required_section_the_template_lacks_is_named_not_claimed_merged(self):
        r = self.repo(remote=False)
        r.write('CLAUDE.md', '# Mine\n'); r.write('tod.config.json', json.dumps({'claude_md_sections': ['## Helpers', '## House rules']}))
        r.commit('mine')
        rc, out = adopt(r)
        self.assertIn('merged CLAUDE.md: appended ## Helpers from', out)
        self.assertIn('MERGE BY HAND: CLAUDE.md lacks ## House rules', out)
        self.assertNotIn('## House rules', r.read('CLAUDE.md'))

    def test_a_second_run_writes_and_logs_nothing_and_restamp_only_restamps(self):
        r = self.repo()
        adopt(r)
        log = r.read('.scratch/tod/harness-log.jsonl')
        rc, out = adopt(r)
        self.assertIn('nothing new was written: no change-log entry', out)
        self.assertEqual(r.read('.scratch/tod/harness-log.jsonl'), log)
        hand = r.read('.scratch/HANDOFF.md')
        r.write('.scratch/HANDOFF.md', hand.replace('**Last updated:** 20', '**Last updated:** 19'))
        r.git('add', '.scratch')
        self.assertNotEqual(r.tool(os.path.join(r.d, 'tod/tools/tod/lanes.py'), '--check-handoff')[0], 0)
        rc, out = adopt(r, '--restamp')
        self.assertEqual(rc, 0, out)
        self.assertEqual(r.read('.scratch/HANDOFF.md').replace(util.stamp(), 'T'), hand.replace(hand[hand.index('**Last updated:** ') + 18:][:16], 'T'))
        r.git('add', '.scratch')
        self.assertEqual(r.tool(os.path.join(r.d, 'tod/tools/tod/lanes.py'), '--check-handoff')[0], 0)


class OneBranch(unittest.TestCase):
    """The default config: the working branch is the ship branch, so the handoff's own commit moves the ship head."""

    def setUp(self):
        self.r = util.Repo(bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('package.json', json.dumps({'version': '1.0.0'})); self.r.write('src/app.js', 'let a = 1;\n')
        self.ship = self.r.commit('v1.0.0: first', push=True)

    def check(self):
        self.r.git('add', '-A')
        return self.r.tool('lanes.py', '--check-handoff')

    def test_the_production_line_survives_the_handoffs_own_push(self):
        self.r.write('.scratch/HANDOFF.md', util.handoff(production=f'v1.0.0** (main `{self.ship[:7]}`'))
        self.assertEqual(self.check()[0], 0)
        self.r.commit('handoff', push=True)                                   # the ship branch's head is now the handoff's commit
        self.r.write('.scratch/HANDOFF.md', util.handoff(production=f'v1.0.0** (main `{self.ship[:7]}`') + '\nmore\n')
        rc, out = self.check()
        self.assertEqual(rc, 0, out)
        self.r.commit('handoff again', push=True)
        self.r.write('src/app.js', 'let a = 2;\n'); self.r.commit('v1.0.1: an app change', push=True)   # a real ship since
        self.r.write('.scratch/HANDOFF.md', util.handoff(production=f'v1.0.0** (main `{self.ship[:7]}`') + '\nlater\n')
        rc, out = self.check()
        self.assertEqual(rc, 1); self.assertIn('Production says', out)


class Branches(unittest.TestCase):
    def test_a_base_only_on_the_remote_and_a_prefix_with_no_slash(self):
        cfg = dict(util.CONFIG, side_branch_prefix='agent-', gate_branch_prefix='agent-gate-')
        r = util.Repo(config=cfg, bare_remote=True); self.addCleanup(r.close)
        r.write('package.json', json.dumps({'version': '1.0.0'})); r.write('src/app.js', 'let a = 1;\n'); r.write('tests/a.test.js', 'x\n')
        r.write('rig/switches.mjs', 'export const SWITCHES = {};\n')
        head = r.commit('v1.0.0: first', push=True)
        r.git('checkout', '-q', '-b', 'agent-gate-1'); r.write('src/app.js', 'let a = 2;\n'); r.commit('release')
        r.git('push', '-q', 'origin', 'agent-gate-1')
        r.git('checkout', '-q', '-b', 'agent-fix'); r.write('tests/a.test.js', 'x\ny\n'); r.write('rig/probe.mjs', '1\n'); r.commit('fix')
        r.git('push', '-q', 'origin', 'agent-fix'); r.git('checkout', '-q', 'main')
        r.git('branch', '-q', '-D', 'agent-gate-1', 'agent-fix'); r.git('fetch', '-q', 'origin')   # both only on the remote now
        r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard. tripwire\n')
        row = '| 1 | **FixTod** | - | `agent-fix` (base `agent-gate-1`) | building |'
        r.write('.scratch/HANDOFF.md', util.handoff(production=f'v1.0.0** (main `{head[:7]}`', lanes=row)); r.commit('handoff')
        out = r.tool('lanes.py')[1]
        self.assertIn('TIER BELOW DIFF: FixTod: brief says standard, diff shows tests', out)       # the base resolved on the remote
        self.assertIn('HARNESS ON A BRANCH ONLY', out); self.assertIn('origin/agent-fix', out)     # the prefix matched without a slash
        self.assertIn('agent-gate-1 is ahead of main', out)                                        # and the gate branch is seen waiting


class TripwireLeads(unittest.TestCase):
    """The round's own tripwire (2026-11-28)."""

    def test_a_preship_row_with_a_shorter_hash_still_covers_the_seam(self):
        r = util.Repo(bare_remote=True); self.addCleanup(r.close)
        r.write('package.json', json.dumps({'version': '1.0.0'})); r.write('src/app.js', 'export function a() { return 1; }\n')
        head = r.commit('v1.0.0: first', push=True)
        r.write('.scratch/tod/tripwire-log.md', f'# log\n\n- {util.stamp(-7200).replace(" ", "T")}Z · old run · NONE\n'); r.commit('log', push=True)
        for name, text in (('one', 'export function a() { return 2; }\n'), ('two', 'export function a() { return 1; }\nexport function b() {}\n')):
            r.git('checkout', '-q', '-b', f'tod/{name}', head); r.write('src/app.js', text); r.commit(name)
        r.git('checkout', '-q', 'main')
        r.git('merge', '-q', '--no-ff', '-m', 'Merge tod/one: one', 'tod/one')
        r.git('merge', '-q', '--no-ff', '-X', 'theirs', '-m', 'Merge tod/two: two', 'tod/two')
        r.write('package.json', json.dumps({'version': '1.1.0'}))
        ship = r.commit('Release v1.1.0: second', push=True)                       # the "Release v" subject is a ship too
        def lanes(ledger):
            r.write('.scratch/tod/ledger.md', '| When | Question | Model | Result |\n|---|---|---|---|\n' + ledger)
            r.write('.scratch/HANDOFF.md', util.handoff(production=f'v1.1.0** (main `{ship[:7]}`')); r.commit('h')
            return r.tool('lanes.py')[1]
        self.assertIn('SEAM: Release v1.1.0', lanes(''))
        self.assertIn('SEAM: ', lanes(f'| {util.stamp()} | pre-ship review of another release (`1234567`) | Claude Fable 5.2 | ship |\n'))
        self.assertIn('SEAM: ', lanes(f'| {util.stamp()} | a design question about {ship[:7]} | Claude Fable 5.2 | fine |\n'))   # not a pre-ship row
        self.assertNotIn('SEAM: ', lanes(f'| {util.stamp()} | pre-ship review of the release (`{ship[:7]}`) | Claude Fable 5.2 | ship |\n'))
        self.assertNotIn('SEAM: ', lanes(f'| {util.stamp()} | pre-ship review of the release (`{ship[:12]}`) | Claude Fable 5.2 | ship |\n'))

    def test_a_row_names_a_commit_by_a_shorter_or_a_longer_hash(self):
        sys.path.insert(0, util.TOOLS)
        os.environ['TOD_REPO'] = util.HOME
        try:
            import lanes
        finally:
            del os.environ['TOD_REPO']
        self.assertTrue(lanes.names('32b0f2b7', '| pre-ship review of `tod/gate-1` (`32b0f2b`) |'))      # the row wrote 7, git printed 8
        self.assertTrue(lanes.names('32b0f2b', 'run on 32b0f2b7c9d0'))
        self.assertFalse(lanes.names('32b0f2b7', '| pre-ship review of (`32b0f2c`) and 1234567 |'))
        self.assertFalse(lanes.names('32b0f2b7', 'no hash here, only 32b0 and words'))

    def test_only_a_helper_whose_brief_asks_for_it_owes_a_checks_line(self):
        r = util.Repo(); self.addCleanup(r.close)
        r.write('.scratch/tod/doctod-brief.md', '# DocTod brief — docs only\n\nDocs only: no tripwire is owed.\n')
        r.write('.scratch/tod/doctod-report.md', '# report\n')
        r.write('.scratch/tod/fixtod-brief.md', '# FixTod brief\n\nTier: standard. tripwire. Its last line: `CHECKS tier=<t> ...`\n')
        r.write('.scratch/tod/fixtod-report.md', '# report\n')
        r.write('.scratch/tod/losttod-report.md', '# report with no brief\n')
        rows = '| 1 | **DocTod** | - | `tod/doc` from `main` | ready |\n| 2 | **FixTod** | - | `tod/fix` from `main` | ready |'
        r.write('.scratch/HANDOFF.md', util.handoff(lanes=rows)); r.commit('x')
        out = r.tool('lanes.py')[1]
        self.assertIn('REPORT WITHOUT CHECKS LINE: .scratch/tod/fixtod-report.md', out)
        self.assertIn('REPORT WITHOUT CHECKS LINE: .scratch/tod/losttod-report.md', out)
        self.assertNotIn('doctod-report.md', out)

    def test_a_version_file_that_is_no_object_is_no_version(self):
        r = util.Repo(config=False, bare_remote=True); self.addCleanup(r.close)
        r.write('package.json', '[1]\n'); head = r.commit('odd', push=True)
        rc, out = adopt(r)
        self.assertEqual(rc, 0, out); self.assertIn(f'(main `{head[:7]}`', r.read('.scratch/HANDOFF.md'))
        env = {k: v for k, v in os.environ.items() if k != 'TOD_REPO'}
        ln = subprocess.run([sys.executable, 'tod/tools/tod/lanes.py'], cwd=r.d, capture_output=True, text=True, env=env)
        self.assertEqual(ln.returncode, 0, ln.stderr); self.assertIn('== before ending the turn', ln.stdout)

    def test_the_hook_is_found_from_any_folder_and_by_an_absolute_path(self):
        r = util.Repo(config=False); self.addCleanup(r.close)
        r.write('src/app.js', '1\n'); r.commit('app')
        adopt(r, '--no-hook')
        r.git('add', '-A'); r.git('commit', '-q', '--no-verify', '-m', 'adopt')
        env = {k: v for k, v in os.environ.items() if k != 'TOD_REPO'}
        lanes = lambda cwd: subprocess.run([sys.executable, os.path.join(r.d, 'tod/tools/tod/lanes.py')], cwd=cwd, capture_output=True, text=True, env=env).stdout
        self.assertIn('HOOK NOT INSTALLED', lanes(r.d))
        hook = os.path.join(r.d, '.git', 'hooks', 'pre-commit')
        with open(hook, 'w') as f:
            f.write('#!/bin/sh\nsh tod/tools/hooks/pre-commit || exit 1\n')
        self.assertNotIn('HOOK NOT INSTALLED', lanes(r.d))
        self.assertNotIn('HOOK NOT INSTALLED', lanes(r.tmp.name))                   # the same from another folder
        os.remove(hook)
        r.git('config', 'core.hooksPath', os.path.join(r.d, 'tod', 'tools', 'hooks'))   # an absolute path
        self.assertNotIn('HOOK NOT INSTALLED', lanes(r.d))
        st = subprocess.run([sys.executable, 'tod/tools/harness/selftest.py'], cwd=r.d, capture_output=True, text=True, env=dict(env, TOD_SELFTEST='1'))
        self.assertIn('ok   hook', st.stdout)


class Portable(unittest.TestCase):
    def test_the_lane_check_runs_without_posix_only_calls(self):
        """No os.statvfs or os.sysconf (native Windows Python has neither): the lane check still runs, lists what `ps`
        can show, and says the job count is unknown, which is not quiet."""
        r = util.Repo(); self.addCleanup(r.close)
        r.write('.scratch/HANDOFF.md', util.handoff()); r.commit('h')
        site = os.path.join(r.tmp.name, 'site'); os.makedirs(site)
        with open(os.path.join(site, 'sitecustomize.py'), 'w') as f:
            f.write("import os\nfor n in ('statvfs', 'sysconf'):\n    if hasattr(os, n): delattr(os, n)\n")
        rc, out = r.tool('lanes.py', env={'PYTHONPATH': site})
        self.assertEqual(rc, 0, out); self.assertIn('== before ending the turn', out)
        self.assertRegex(out, r'the count is unknown|the job list is unknown')
        self.assertIn('== NOT QUIET: the job list is unknown on this system', out)

    def test_ps_elapsed_times(self):
        sys.path.insert(0, util.TOOLS)
        os.environ['TOD_REPO'] = util.HOME
        try:
            import lanes
        finally:
            del os.environ['TOD_REPO']
        self.assertEqual([lanes.etime(x) for x in ('00:07', '12:34', '01:02:03', '2-01:02:03')], [7, 754, 3723, 176523])


LEDGER = '''# Ledger

| When | Question | Model | Result |
|---|---|---|---|
| 2026-01-02 10:00 | pre-ship review of v1 | Claude Fable 5.2 | 1 major: the off path differs. Fix first. |
| 2026-01-03 10:00 | pre-ship review of v2 | Claude Fable 5.2 | **ship**: no findings. Critic: no gaps. |
'''


class Tally(unittest.TestCase):
    def test_runs_and_catches_per_check(self):
        r = util.Repo(); self.addCleanup(r.close)
        r.write('.scratch/tod/onetod-report.md', '# r\n\nCHECKS tier=standard triggers=tests reviewer=B0/M1/m2 fixed=1 tripwire=2/1 mutants=1/1 brief=abc1234 wall_min=40\n')
        r.write('.scratch/tod/twotod-report.md', '# r\n\n`CHECKS tier=fast triggers=- reviewer=- fixed=- tripwire=0/0 mutants=- brief=abc1234 wall_min=10`\n')
        r.write('.scratch/tod/oldtod-report.md', '# r\n\nno line\n')
        r.write('.scratch/tod/tripwire-log.md', '# log\n\n- 2026-01-02T10:00Z · aaaaaaa..bbbbbbb (tod/one) · Tod\'s tripwire on OneTod\'s commits after its own run · 2 leads, 1 fixed\n'
                '- 2026-01-02T11:00Z · aaaaaaa..ccccccc · the seam of v1 · NONE\n- 2026-01-02T12:00Z · aaaaaaa..ddddddd · after its own run · two minors, both later\n')
        r.write('.scratch/tod/ledger.md', LEDGER)
        r.write('.scratch/tod/handoff-archive.md', '# Archive\n\n## 2026-01-02: done\n\n- GateTod1 (\\$2.00): `tod/gate-1` `abc1234`: FAIL (2)\n- GateTod2 (\\$2.00): `tod/gate-2` `abc1235`: PASS\n')
        r.commit('records')
        rc, out = r.tool('tally.py')
        self.assertEqual(rc, 0, out)
        row = lambda name: next(l.split() for l in out.splitlines() if l.strip().startswith(name))
        self.assertEqual(row('helper reviewer')[2:4], ['1', '1'])
        self.assertEqual(row('helper tripwire')[2:4], ['2', '1'])
        self.assertEqual(row("Tod's post-run tripwire")[3:5] + row("Tod's post-run tripwire")[-1:], ['1', '1', '1'])   # one row unparsed
        self.assertEqual(row('seam tripwire')[2:4], ['1', '0'])
        self.assertEqual(row('pre-ship review')[2:4], ['2', '1'])
        self.assertEqual(row('gate')[1:3], ['2', '1'])
        self.assertIn('reports: 3 read, 2 with a CHECKS line, unparsed 1', out)
        self.assertEqual(row('gate')[1:3], [x for x in r.tool('tally.py', '--since', '2026-01-02')[1].splitlines() if x.strip().startswith('gate')][0].split()[1:3])
        self.assertIn(' 0 ', [l for l in r.tool('tally.py', '--since', '2030-01-01')[1].splitlines() if l.strip().startswith('gate')][0])

    def test_a_report_without_its_checks_line_is_flagged_by_the_lane_check(self):
        r = util.Repo(); self.addCleanup(r.close)
        r.write('.scratch/tod/onetod-brief.md', '# OneTod brief\n\nTier: standard. tripwire. Its last line: `CHECKS tier=<t> ...`\n')
        r.write('.scratch/tod/onetod-report.md', '# report\n\nno line\n')
        r.write('.scratch/HANDOFF.md', util.handoff(lanes='| 1 | **OneTod** | - | `tod/one` from `main` | ready |')); r.commit('x')
        self.assertIn('REPORT WITHOUT CHECKS LINE: .scratch/tod/onetod-report.md', r.tool('lanes.py')[1])
        r.write('.scratch/tod/onetod-report.md', '# report\n\nCHECKS tier=standard reviewer=B0/M0/m0 fixed=0 tripwire=0/0 brief=abc1234\n'); r.commit('y')
        self.assertNotIn('REPORT WITHOUT CHECKS LINE', r.tool('lanes.py')[1])


class Event(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(); self.addCleanup(self.r.close)
        rows = f'| 1 | **FixTod** | `{SESSION}` | `tod/fix` from `main` | ready |\n| 2 | **DocTod** | - | `tod/doc` from `main` | building |'
        self.r.write('.scratch/HANDOFF.md', util.handoff(when='2026-01-01 00:00', lanes=rows))
        self.r.write('.scratch/tod/handoff-archive.md', '# Archive\n\n## 2026-01-02: helpers done\n\n')
        self.r.write('.scratch/tod/tripwire-log.md', '# log\n\n')
        self.r.commit('state')

    def done(self, *extra):
        return self.r.tool('tod_event.py', 'done', 'FixTod', '--session', SESSION, '--branch', 'tod/fix', '--hash', 'abc1234', *extra)

    def test_a_done_line_is_archived_logged_and_taken_out_of_the_lane_table(self):
        rc, out = self.done('--cost', '7.5', '--tripwire', 'abc1234..def5678 · 2 leads, 1 fixed', '--commit')
        self.assertEqual(rc, 0, out)
        self.assertIn('- FixTod (\\$7.50): `tod/fix` `abc1234`: results in `.scratch/tod/fixtod-report.md` on its branch', self.r.read('.scratch/tod/handoff-archive.md'))
        self.assertRegex(self.r.read('.scratch/tod/tripwire-log.md'), r"- \d{4}-\d\d-\d\dT\d\d:\d\dZ · abc1234\.\.def5678 \(tod/fix\) · Tod's tripwire on FixTod's commits after its own run · 2 leads, 1 fixed\n")
        hand = self.r.read('.scratch/HANDOFF.md')
        self.assertNotIn('FixTod', hand); self.assertIn('**DocTod**', hand); self.assertIn(f'**Last updated:** {util.stamp()[:13]}', hand)
        self.assertEqual(self.r.git('log', '-1', '--format=%s'), 'FixTod done: tod/fix abc1234, archived')
        self.assertEqual(self.r.git('status', '--porcelain'), '')
        self.assertIn("Tod's post-run tripwire", self.r.tool('tally.py')[1])           # the row is in the form tally.py counts
        self.assertIn('| Lane |', hand)                                                 # the table's header stays for the lane check

    def test_a_refusal_writes_nothing(self):
        before = {f: self.r.read(f) for f in ('.scratch/HANDOFF.md', '.scratch/tod/handoff-archive.md', '.scratch/tod/tripwire-log.md')}
        for extra in (['--cost', 'lots'], ['--cost', '1', '--tripwire', 'abc1234..def5678 · looked fine'], ['--cost', '1', '--tripwire', 'no range · NONE']):
            rc, out = self.done(*extra)
            self.assertEqual(rc, 2, out)
        rc, out = self.r.tool('tod_event.py', 'done', 'FixTod', '--session', 'session_ZZZZZZZZZZZZZZZZZZZZZZZZ', '--branch', 'tod/fix', '--hash', 'abc1234', '--cost', '1')
        self.assertEqual(rc, 2); self.assertIn("lane row names", out)
        self.assertEqual(self.r.tool('tod_event.py', 'done', 'NopeTod', '--session', SESSION, '--branch', 'tod/x', '--hash', 'abc1234', '--cost', '1')[0], 2)
        self.assertEqual({f: self.r.read(f) for f in before}, before)


class Gates(unittest.TestCase):
    def setUp(self):
        self.r = util.Repo(config=dict(util.CONFIG, brief={'regate_full': ['src/core/']}), bare_remote=True); self.addCleanup(self.r.close)
        self.r.write('rig/switches.mjs', "export const SWITCHES = {\n    AA: { what: 'x', off(d) {} },\n};\n")
        self.r.write('src/app.js', 'let a = 1;\n'); self.r.write('src/core/x.js', '1\n'); self.r.write('.scratch/HANDOFF.md', util.handoff())
        self.first = self.r.commit('base', push=True)

    def gate(self, *args):
        return self.r.tool('brief.py', 'GateTod2', '--kind', 'gate', '--branch', 'tod/gate-2', '--old', 'abc1234', '--stdout', '--parent', SESSION, *args)

    def test_a_split_gate_names_one_head_and_its_part(self):
        self.assertNotEqual(self.gate('--part', 'e2e')[0], 0)                             # no head
        rc, out = self.gate('--part', 'e2e', '--head', 'def5678')
        self.assertEqual(rc, 0, out)
        self.assertIn('freeze `def5678`', out); self.assertIn('Split gate, e2e part', out); self.assertIn('`brief <brief commit>` and `part e2e`', out)
        self.assertIn('The e2e suite', out); self.assertNotIn('The comparison', out)
        rigs = self.gate('--part', 'rigs', '--head', 'def5678')[1]
        self.assertIn('The comparison', rigs); self.assertNotIn('The e2e suite', rigs)
        self.assertIn('.scratch/tod/gate-standing.md', out)                              # the standing brief, not the page itself

    def test_a_regate_reads_its_delta(self):
        self.r.git('checkout', '-q', '-b', 'tod/gate-2'); self.r.write('src/app.js', 'let a = 2;\n'); self.r.commit('fix'); self.r.git('push', '-q', 'origin', 'tod/gate-2')
        rc, out = self.gate('--regate', self.first[:8])
        self.assertEqual(rc, 0, out); self.assertIn('the re-gate for', out); self.assertNotIn('the full rigs', out)
        self.r.write('src/core/x.js', '2\n'); self.r.commit('core fix'); self.r.git('push', '-q', 'origin', 'tod/gate-2')
        rc, out = self.gate('--regate', self.first[:8])
        self.assertIn('the full rigs added', out); self.assertIn('the full rigs, in place of the quick comparison: Re-gate', out)
        self.assertNotEqual(self.gate('--regate', 'zzzzzzz')[0], 0)                      # a first head git can't read
        self.assertNotEqual(self.r.tool('brief.py', 'DocTod', '--kind', 'docs', '--regate', self.first[:8], '--stdout')[0], 0)

    def test_a_lens_that_asks_for_failing_tests_is_not_said_twice(self):
        b = lambda *a: self.r.tool('brief.py', 'FixTod', '--kind', 'builder', '--base', 'origin/main', '--stdout', *a)[1]
        self.assertEqual(b('--lens', 'the off path. Each new test fails on the base.').count('fails on'), 1)
        out = b('--lens', 'the off path.')
        self.assertIn('lens: the off path. It checks that each new or changed test fails on `origin/main`.', out)
        self.assertNotIn('TOD: the lens', out)


if __name__ == '__main__':
    unittest.main()
