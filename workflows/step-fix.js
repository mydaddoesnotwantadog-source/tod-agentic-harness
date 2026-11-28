export const meta = {
  name: 'step-fix',
  description: 'Fix a step\'s findings with one fixer, then one verifier re-runs each finding\'s repro and the quick comparison; time-boxed',
  whenToUse: 'After step-build (or a red-team verdict) produced findings. Owner decisions and design trade-offs are not findings: settle them first (docs/playbook.md §2.6). Fix commits made after the helper\'s own tripwire get a run of their own (CLAUDE.md, Red team).',
  phases: [
    { title: 'Fix', detail: 'one fixer, each fix checked by its finding\'s repro' },
    { title: 'Verify', detail: 'each repro re-run, plus the quick comparison' },
  ],
}
// args: { sp, wt, old, spec, findings: [{id, severity, where, problem, repro, fix}] or groups of them ([[...], [...]]: one short
//   fixer per group, in order, so a restart loses at most one group), compareCmd, minutes: {fix (per group), verify} }
const VERSION = '2026-11-19a' // bump on every edit: the run's first log line shows which template ran
log(`step-fix ${VERSION}`)
const a = args || {}
for (const k of ['sp', 'wt', 'old', 'spec', 'findings', 'compareCmd']) if (!a[k]) throw new Error(`step-fix: args.${k} is required`)
if (!Array.isArray(a.findings)) throw new Error('step-fix: args.findings must be an array, not a JSON string')
const groups = Array.isArray(a.findings[0]) ? a.findings : [a.findings]
const all = groups.flat()
const m = { fix: 60, verify: 30, ...(a.minutes || {}) }
const RULES = `
Hard rules (docs/playbook.md §4):
- Work only inside ${a.wt} and your scratch folder ${a.sp}/<your label>/. Never edit ${a.old}.
- Git: read-only commands only; Claude commits. Follow ${a.wt}/CLAUDE.md. Check every number by running code.
- Time box: report within the minutes your phase allows. Quick rigs only; never two heavy rigs at once (check \`ps\` first). Side rigs count as heavy. A rig you leave running in the background reads a frozen copy of the tree (cp -r it to your scratch folder), never files you are still editing. Stop only your own jobs, by PID: never pkill by pattern (other agents' rigs share this machine). Your final message is your result: never end your turn while a job you started is still running (its notification never reaches you once you've returned). Run rigs in the foreground (a timeout up to 10 min), or start them in the background and wait with an until-loop on their output file; a result of "waiting for the run" is a failed phase.
- The tree may already hold part of this work from an interrupted attempt (a container restart): read \`git -C ${a.wt} diff\` and \`git -C ${a.wt} status\` first, and carry on from there.
- A fix that trades one measured thing for another (it clears a finding but costs a bar, another finding, or a number users feel): don't choose. Put it behind a switch, measure both settings, report both under owner_or_red_team, and mark the finding "partly fixed" or "not fixed". Never tune a knob past what the finding asked to make its own repro pass.
- "fixed" means every case in the finding's repro holds. Any case left: "partly fixed", naming it.`
const DONE = { type: 'object', properties: {
  per_finding: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, outcome: { type: 'string', enum: ['fixed', 'partly fixed', 'not fixed', 'disputed'] }, evidence: { type: 'string' } }, required: ['id', 'outcome', 'evidence'] } },
  tests: { type: 'string' }, summary: { type: 'string' }, owner_or_red_team: { type: 'array', items: { type: 'string' } } },
  required: ['per_finding', 'tests', 'summary', 'owner_or_red_team'] }

phase('Fix')
const fixes = []
for (const [g, group] of groups.entries()) {
  const label = groups.length > 1 ? `fix:${g + 1}/${groups.length}` : 'fix'
  const r = await agent(`Fix these findings in ${a.wt} (spec ${a.spec}). Each fix stays behind the right seam, so the exact gate against ${a.old} still holds (${a.compareCmd}). Check each fix with its finding's own repro. If you disagree with a finding, don't change the code: say why, with evidence. Run the project's tests (unit; e2e for files you touched) and the quick comparison, and add a fix-round section to the build notes.${groups.length > 1 ? ` This is group ${g + 1} of ${groups.length}: fix only these; the others are done before or after you.` : ''}
Findings:
${JSON.stringify(group, null, 1)}
Time box: about ${m.fix} minutes.
${RULES}`, { label, phase: 'Fix', schema: DONE })
  fixes.push(r)
  log(`${label}: ${r ? r.per_finding.map(f => f.id + ' ' + f.outcome).join(', ') : 'returned nothing'}`)
}
const fix = { per_finding: fixes.filter(Boolean).flatMap(f => f.per_finding), summary: fixes.filter(Boolean).map(f => f.summary).join('\n\n'),
  tests: fixes.filter(Boolean).map(f => f.tests).at(-1) || '', owner_or_red_team: fixes.filter(Boolean).flatMap(f => f.owner_or_red_team) }

phase('Verify')
const verify = await agent(`Re-check the fixes in ${a.wt} (spec ${a.spec}). For each finding below, re-run its repro and say fixed / partly fixed / not fixed, with the output. Then run the quick comparison against ${a.old} (${a.compareCmd}) and report anything new. Do not edit files in ${a.wt}.
Findings:
${JSON.stringify(all, null, 1)}
The fixer said: ${fix ? fix.summary : '(the fixer returned nothing)'}
Time box: about ${m.verify} minutes.
${RULES}`, { label: 'verify', phase: 'Verify', schema: DONE })

return { fix, verify }
