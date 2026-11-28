// The pre-ship review workflow (playbook §2 and §6): independent lenses on a release tree, each serious finding attacked
// by two refuters, then a completeness critic. A template, not a saved workflow: copy it, change the lines marked EDIT
// (the tree, the heads, the scratch folder, COMMON's description of the release, the lenses that fit it), and pass the
// edited text to the Workflow tool as `script`.
// - A lens that measures (layout, size, the comparison) gets a child session on a helper machine to run its probe and
//   report the numbers; the lens reads them. Probes never run on the coordinating session's machine.
// - A screens lens with an accessibility pass when the release changes what a screen draws.
// - The tripwire lens only on a seam: two or more builder branches touching the same module. Never for a single-branch
//   release (CLAUDE.md, Red team). Its result is the release's seam tripwire: log it in the tripwire log with the ship
//   diff's range (BASE..HEAD).
// meta must stay a pure literal: change its name and description by hand. Agents never touch git and work from their
// scratch folder (2026-11-17: a review agent's probe output landed in the repo root).
export const meta = {
  name: 'preship-template',
  description: 'Template: edit the EDIT lines (tree, heads, scratch folder, the release) before running',
  phases: [{ title: 'Review' }, { title: 'Refute' }, { title: 'Completeness' }],
}
const TREE = '<the release worktree>', BASE = '<shipped hash>', HEAD = '<release head hash>' // EDIT
const SCR = '<this session\'s scratchpad>/preship-<n>' // EDIT: your own scratchpad path
const USER = 'the user' // EDIT: who a defect reaches, in the product's words
const COMMON = /* EDIT: the release's branches, switches and reports */ `The release tree is ${TREE} (head ${HEAD}); the shipped version is ${BASE}. READ-ONLY: never edit the tree, never a git write, never a command that asks for permission; write only under ${SCR}/<your label>/ (cd there first). The release merges:
- <branch>: <its switch and what it changes, in one sentence>
- <branch>: <...>
Reports: <paths of the builders' reports>. The diff: git -C ${TREE} diff ${BASE} ${HEAD}. Report within about 40 minutes: findings that hold at ${HEAD} and were not already so at ${BASE}, each with where, what and a fix; severity blocker (harms ${USER} or loses data), major (wrong behaviour ${USER} meets) or minor.`
const LENSES = [ // EDIT: one lens per risk this release carries; never two on one lens
  { key: 'behaviour', model: undefined, prompt: `You are the pre-ship reviewer, lens: the critical path's behaviour. Read the diff's critical-path files whole, not as hunks. For each changed rule: what does ${USER} get now, in which order and when, and where can two of this release's changes meet? ${COMMON}` },
  { key: 'tests', model: undefined, prompt: `You are the pre-ship reviewer, lens: switches and tests. (1) For each switch this release adds or turns on: does turning it off (the switch registry) give exactly the shipped behaviour? Read each off path. (2) For each new or changed test: can it fail? Run it against ${BASE}'s code where you can (a copy under your scratch folder). ${COMMON}` },
  // Only on a seam:
  { key: 'tripwire', model: 'sonnet', prompt: `You are a tripwire reviewer. The change: git -C ${TREE} diff ${BASE} ${HEAD} (a ship diff merging several branches). Read it in full, then the files where two branches' changes meet. Report only what you can point to: a defect, silence where the code should speak, a test that can't fail. ${COMMON}` },
]
const FS = { type: 'object', properties: { findings: { type: 'array', items: { type: 'object', properties: {
  severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, where: { type: 'string' }, what: { type: 'string' }, fix: { type: 'string' } },
  required: ['severity', 'where', 'what', 'fix'] } }, summary: { type: 'string' } }, required: ['findings', 'summary'] }
const RS = { type: 'object', properties: { refuted: { type: 'boolean' }, reason: { type: 'string' } }, required: ['refuted', 'reason'] }
const REFUTERS = [
  { key: 'reach', text: 'Lens: reachability. Is the code path reachable with the switch settings this release ships and in real use? Trace it in the code.' },
  { key: 'repro', text: 'Lens: reproduction. Write the smallest probe or unit test against the tree that shows the defect (or shows it cannot happen); run it and quote its output.' },
]
const results = await pipeline(LENSES,
  l => agent(l.prompt, { label: `review:${l.key}`, phase: 'Review', schema: FS, ...(l.model ? { model: l.model } : {}) }),
  (r, l) => {
    const serious = (r?.findings ?? []).filter(f => f.severity !== 'minor')
    if (!serious.length) return { lens: l.key, r, refs: [] }
    return parallel(serious.flatMap(f => REFUTERS.map(rf => () => agent(`Try to refute this pre-ship finding about the release tree ${TREE} (head ${HEAD}, base ${BASE}; read-only; cd into ${SCR}/refute-${rf.key}/ first and write only there; about 20 minutes). ${rf.text} Default to refuted=true if it doesn't hold at ${HEAD}, was already so at ${BASE}, or can't happen in real use. Finding: ${JSON.stringify(f)}`, { label: `refute:${l.key}:${rf.key}`, phase: 'Refute', schema: RS }).then(v => ({ f, rf: rf.key, v })))))
      .then(refs => ({ lens: l.key, r, refs: (refs ?? []).filter(Boolean) }))   // a refuter that failed resolves to null
  })
const done = results.filter(Boolean)
const digest = done.map(x => `${x.lens}: ${x.r?.summary ?? '(no answer)'}; findings ${JSON.stringify((x.r?.findings ?? []).map(f => ({ s: f.severity, w: f.where, what: f.what.slice(0, 300) })))}`).join('\n')
phase('Completeness')
const CS = { type: 'object', properties: { gaps: { type: 'array', items: { type: 'object', properties: { what: { type: 'string' }, why: { type: 'string' }, check: { type: 'string' } }, required: ['what', 'why', 'check'] } } }, required: ['gaps'] }
const critic = await agent(`You are the completeness critic for a pre-ship review of the release tree ${TREE} (head ${HEAD}, base ${BASE}; read-only). The reviewers' summaries and findings:\n${digest}\n\nWhat did they leave unchecked that could change what ${USER} gets or harm them: a switch interaction nobody read, a file in the diff nobody opened (git -C ${TREE} diff --stat ${BASE} ${HEAD}), a claim in a report nobody verified? For each gap, check it yourself in the code (about 25 minutes) and report only the gaps that remain after your check, each with what you checked. Empty list if none. ${COMMON}`, { label: 'critic', phase: 'Completeness', schema: CS })
// A finding stands when no refuter refuted it (one whose refuters did not all answer says so: unrefuted_because_unanswered); a split verdict goes to the coordinating session to settle by reading both.
const verdicts = done.map(x => ({ lens: x.lens, summary: x.r?.summary, minors: (x.r?.findings ?? []).filter(f => f.severity === 'minor'),
  serious: (x.r?.findings ?? []).filter(f => f.severity !== 'minor').map(f => {
    const refs = x.refs.filter(y => y && y.f === f)
    const refuted = refs.filter(y => y.v?.refuted).length
    return { ...f, stands: refuted === 0, unrefuted_because_unanswered: refs.length < REFUTERS.length, split: refuted > 0 && refuted < refs.length, refuters: refs.map(y => ({ lens: y.rf, refuted: y.v?.refuted ?? null, reason: y.v?.reason ?? '(no answer)' })) }
  }) }))
return { verdicts, gaps: critic?.gaps ?? [], unanswered: LENSES.length - done.length }
