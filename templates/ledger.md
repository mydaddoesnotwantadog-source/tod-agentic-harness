# Review ledger

One entry per large-model review call (the pre-ship review, Claude Fable 5.2 by default; or a second-vendor review the owner pasted by hand): what was asked, at what effort, the cost, how it did, and what to change next time. Use it to tune effort and prompts. Tripwire runs go in `tripwire-log.md`, not here.

<!-- An example row (rows start `| ` and a year at the line's first column; this one is indented so no tool reads it; add rows under the table). A pre-ship row names the release it reviewed, by its commit or an `a..b` range: the lane check reads that to see a release's seam was covered:
     | YYYY-MM-DD HH:MM | Pre-ship review of the release on `tod/gate-1` (`abc1234`): the merge seams and the new switch's off path | Claude Fable 5.2 · high | 9 min | 210k / 640k / 18k / 6k | none | 1 major (the off path skipped a fallback; fixed `def5678`), 2 minor (follow-ups); its quotes checked exact | -->

| When (UTC) | Question | Model · effort | Time | Tokens in / cached / out / thinking | Limit | Result |
|---|---|---|---|---|---|---|
