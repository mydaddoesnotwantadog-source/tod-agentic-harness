// compare.mjs <new tree> <old tree>: the comparison against the shipped version, in miniature (docs/playbook.md §3).
//
// Runs the same cases through both trees. A case whose output differs is classified by the smallest set of switches
// that, turned off on the new side, makes it equal the old. Prints one line per case, then a summary.
// Exit 0 when every difference is explained by switches; 1 when one is UNEXPLAINED (a bug, or a rule with no seam).
// SWITCHES_OFF=D,U turns those off on the new side for the whole run: with every new switch off, the summary must
// read "0 differ". A real project replaces the cases with recorded inputs and the output with what the user gets.
import { pathToFileURL } from 'node:url';
import path from 'node:path';
import { SWITCHES } from './switches.mjs';

const [newTree, oldTree] = process.argv.slice(2);
if (!newTree || !oldTree) { console.error('usage: compare.mjs <new tree> <old tree>'); process.exit(2); }
const load = async t => (await import(pathToFileURL(path.resolve(t, 'app.mjs')).href)).createApp;
const [mkNew, mkOld] = [await load(newTree), await load(oldTree)];
const alwaysOff = (process.env.SWITCHES_OFF || '').split(',').filter(Boolean);
for (const k of alwaysOff) if (!SWITCHES[k]) { console.error(`SWITCHES_OFF: no switch ${k} in the registry`); process.exit(2); }

const CASES = {
    plain: [{ kind: 'note', value: 3 }, { kind: 'note', value: 5 }],
    repeat: [{ kind: 'note', value: 3 }, { kind: 'note', value: 3, repeat: true }],
    urgent: [{ kind: 'warn', value: 9 }],
    both: [{ kind: 'warn', value: 9 }, { kind: 'warn', value: 9, repeat: true }],
};

function run(make, off, events) {
    const app = make();
    for (const k of off) SWITCHES[k].off(app);
    return JSON.stringify(app.lines(events));
}
function* subsets(keys) {   // smallest first
    for (let n = 1; n <= keys.length; n++) {
        const pick = (start, acc) => acc.length === n ? [acc] : keys.slice(start).flatMap((k, i) => pick(start + i + 1, [...acc, k]));
        yield* pick(0, []);
    }
}

let differ = 0, unexplained = 0;
for (const [name, events] of Object.entries(CASES)) {
    const old = run(mkOld, [], events);
    if (run(mkNew, alwaysOff, events) === old) { console.log(`same      ${name}`); continue; }
    differ++;
    const rest = Object.keys(SWITCHES).filter(k => !alwaysOff.includes(k));
    const by = [...subsets(rest)].find(set => run(mkNew, [...alwaysOff, ...set], events) === old);
    if (by) console.log(`differs   ${name}: explained by ${by.join('+')} (${by.map(k => SWITCHES[k].what).join('; ')})`);
    else { unexplained++; console.log(`UNEXPLAINED ${name}: no set of switches restores the shipped output`); }
}
console.log(`${Object.keys(CASES).length} cases, ${differ} differ, ${unexplained} unexplained` + (alwaysOff.length ? ` (off: ${alwaysOff.join(',')})` : ''));
process.exit(unexplained ? 1 : 0);
