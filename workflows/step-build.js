export const meta = {
  name: 'step-build',
  description: 'One risky step: build in a worktree, compare against the shipped version, one independent review; each phase time-boxed',
  whenToUse: 'After the spec for a risky step is written and the owner questions are answered (docs/playbook.md §2). Then the helper\'s own tripwire on the diff, and step-fix on the findings.',
  phases: [
    { title: 'Build', detail: 'one builder in the worktree' },
    { title: 'Compare', detail: 'the exact gate and the classified comparison against the shipped version' },
    { title: 'Review', detail: 'one independent reviewer, the lenses given' },
  ],
}
// args: { sp: scratch dir, wt: the worktree, old: the shipped tree to compare against, spec: the spec path, scope: which spec
//   sections this step builds, compareCmd: the harness command (quick), minutes: {build, compare, review},
//   lenses: what the reviewer looks at, extraBuild / extraCompare: step-specific instructions,
//   upgrade: false while the project has no users but the owner (no legacy-state checks; default true) }
const VERSION = '2026-11-19a' // bump on every edit: the run's first log line shows which template ran
log(`step-build ${VERSION}`)
const a = args || {}
for (const k of ['sp', 'wt', 'old', 'spec', 'scope', 'compareCmd']) if (!a[k]) throw new Error(`step-build: args.${k} is required`)
const UP = a.upgrade !== false
const m = { build: 90, compare: 40, review: 60, ...(a.minutes || {}) }
const RULES = `
Hard rules (docs/playbook.md §4):
- Work only inside ${a.wt} and your scratch folder ${a.sp}/<your label>/. Read ${a.old} (the shipped version) but never edit it.
- Git: read-only commands only; Claude commits.
- Follow ${a.wt}/CLAUDE.md (on-screen text, project rules). Check every number you report by running code.
- Time box: report within the minutes your phase allows, with what is done and what isn't. Run quick rigs; never two heavy rigs at once; the full sweeps run later, once. Side rigs count as heavy. A rig you leave running in the background reads a frozen copy of the tree (cp -r it to your scratch folder), never files you are still editing. Stop only your own jobs, by PID: never pkill by pattern (other agents' rigs share this machine). Your final message is your result: never end your turn while a job you started is still running (its notification never reaches you once you've returned). Run rigs in the foreground (a timeout up to 10 min), or start them in the background and wait with an until-loop on their output file; a result of "waiting for the run" is a failed phase.
- An owner decision or a design trade-off you can't settle: stop on it and report it under owner_or_red_team; don't work around it.`
const DONE = { type: 'object', properties: {
  summary: { type: 'string' }, changes: { type: 'array', items: { type: 'string' } }, tests: { type: 'string' },
  measurements: { type: 'array', items: { type: 'string' } }, not_done: { type: 'array', items: { type: 'string' } },
  owner_or_red_team: { type: 'array', items: { type: 'string' } } },
  required: ['summary', 'changes', 'tests', 'measurements', 'not_done', 'owner_or_red_team'] }
const FIND = { type: 'object', properties: {
  findings: { type: 'array', items: { type: 'object', properties: {
    id: { type: 'string' }, severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, where: { type: 'string' },
    problem: { type: 'string' }, repro: { type: 'string', description: 'script path, command, and what it shows' }, fix: { type: 'string' } },
    required: ['id', 'severity', 'where', 'problem', 'repro', 'fix'] } },
  checks: { type: 'array', items: { type: 'string' } }, owner_or_red_team: { type: 'array', items: { type: 'string' } }, summary: { type: 'string' } },
  required: ['findings', 'checks', 'owner_or_red_team', 'summary'] }

phase('Build')
const build = await agent(`Build ${a.scope} of the spec ${a.spec} in ${a.wt}. Read the spec's sections for this step, ${a.wt}/CLAUDE.md and the code they name first.
Every new rule goes behind a small seam the comparison harness can switch back to the old rule (docs/playbook.md §3). Replace tests rather than layer them. When done: the project's tests (unit and e2e) all pass, and the quick comparison (${a.compareCmd}) shows the exact gate holds. Write build notes next to the spec: what was built, deviations, tests, sizes, open questions.
${a.extraBuild || ''}
Time box: about ${m.build} minutes.
${RULES}`, { label: 'build', phase: 'Build', schema: DONE })
if (!build) return { error: 'build returned nothing' }
log(`built: ${build.tests}`)

phase('Compare')
const compare = await agent(`Compare the build in ${a.wt} with the shipped version ${a.old} (docs/playbook.md §3), for spec ${a.spec} (${a.scope}). Don't trust the builder's notes until checked.
1. The exact gate: with every new rule switched back, the new tree equals the old one exactly (${a.compareCmd}).
2. Classify every difference by the smallest set of switches that explains it; an unexplained one is a finding with a repro.
3. Measure what users feel, against the old tree, where regressions hide (not only what the unit tests assert). Check every simulated input is physically possible (a value that can't jump, a sensor that can't report what it can't measure, real timing); sweep every placement the change depends on (where a boundary, a stop or a second feature sits; an action taken back), not one example, and name the placements driven: a "never" holds only for the layouts measured.
${UP ? "4. If the change touches assets, schemas, stored keys or caches: test an upgrade from a device holding the old version's state (cached files, downloads, settings), in a real browser." : '4. No legacy users yet: skip upgrade checks from an older version\'s state; test a fresh install.'}
${a.extraCompare || ''}
Write a terse comparison report next to the spec. Do not edit app code. Time box: about ${m.compare} minutes.
${RULES}`, { label: 'compare', phase: 'Compare', schema: FIND })

phase('Review')
const review = await agent(`You are the one independent reviewer of ${a.scope} (spec ${a.spec}), built in ${a.wt}; the shipped version is ${a.old}. Start from the spec and the code; read the build notes and the comparison report only after forming your own view.
Lenses: ${a.lenses || 'correctness of the new rules, and what the user feels'}; ${UP ? 'and always: what a user who already has the shipped version on their device sees after the update (cached files, downloads, stored settings).' : 'and always: what a fresh install sees (no legacy users yet: skip upgrade state).'}
Run the project's rigs once, write small repros for anything suspicious, and report findings with severity, file:line, repro and fix. Check that each new or changed test fails on ${a.old} (a test that passes on the shipped version can't catch what it claims; CLAUDE.md, Verification tiers): one that doesn't is a finding. Do not edit app code. Time box: about ${m.review} minutes.
${RULES}`, { label: 'review', phase: 'Review', schema: FIND })

return { build, compare, review }
