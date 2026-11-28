// switches.mjs: the switch registry pattern (docs/playbook.md §3).
//
// Every new rule goes behind a seam the comparison can switch off. Each entry: { what, off(app) }.
//   what   one line a reader of the comparison's output understands: the new rule, and what "off" restores.
//   off()  patches ONE instance (never the module) back to the shipped behaviour. It must throw when the seam it
//          needs is missing, so a renamed seam never classifies silently (need()).
// With every switch off, the new tree must equal the old exactly; then each difference is explained by the smallest
// set of switches that, turned off, removes it, or it is a bug (compare.mjs).
// Keys are short capitals; brief.py --switch reserves a free one, and lanes.py flags a key written twice.
export function need(obj, name) {
    if (typeof obj[name] !== 'function') throw new Error(`switch seam missing: ${name}`);
}

export const SWITCHES = {
    D: { what: 'a repeated event is dropped; off: every event gives a line, as shipped',
         off(app) { need(app, 'keep'); app.keep = () => true; } },
    U: { what: 'an urgent event is in capitals; off: as shipped',
         off(app) { need(app, 'urgent'); app.urgent = () => false; } },
};
