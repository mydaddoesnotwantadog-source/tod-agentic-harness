// The comparison pattern in examples/: each difference explained by a switch; every switch off equals the shipped version;
// a rule with no seam is UNEXPLAINED and fails the run.
import { test } from 'node:test';
import assert from 'node:assert';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EX = path.join(__dirname, '..', 'examples');
const run = (newTree, env = {}) => spawnSync('node', [path.join(EX, 'compare.mjs'), newTree, path.join(EX, 'toy', 'old')], { encoding: 'utf8', env: { ...process.env, ...env } });

test('each difference is explained by the smallest switch set', () => {
    const r = run(path.join(EX, 'toy', 'new'));
    assert.strictEqual(r.status, 0, r.stdout + r.stderr);
    assert.match(r.stdout, /differs   repeat: explained by D /);
    assert.match(r.stdout, /differs   both: explained by D\+U /);
    assert.match(r.stdout, /4 cases, 3 differ, 0 unexplained/);
});

test('every switch off equals the shipped version exactly', () => {
    const r = run(path.join(EX, 'toy', 'new'), { SWITCHES_OFF: 'D,U' });
    assert.strictEqual(r.status, 0);
    assert.match(r.stdout, /4 cases, 0 differ, 0 unexplained/);
});

test('a rule with no seam is unexplained; a missing seam throws', () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'tod-ex-'));
    const src = fs.readFileSync(path.join(EX, 'toy', 'new', 'app.mjs'), 'utf8');
    fs.writeFileSync(path.join(tmp, 'app.mjs'), src.replace('`${e.kind} ${e.value}`', '`${e.kind}: ${e.value}`'));
    let r = run(tmp);
    assert.strictEqual(r.status, 1);
    assert.match(r.stdout, /UNEXPLAINED plain/);
    fs.writeFileSync(path.join(tmp, 'app.mjs'), src.replace(/urgent\(e\) \{[^}]*\},/, '').replace('this.urgent(e)', 'e.value > 8'));
    r = run(tmp);
    assert.notStrictEqual(r.status, 0);
    assert.match(r.stderr, /switch seam missing: urgent/);
    fs.rmSync(tmp, { recursive: true });
});

test('an unknown switch in SWITCHES_OFF is refused', () => {
    assert.strictEqual(run(path.join(EX, 'toy', 'new'), { SWITCHES_OFF: 'ZZ' }).status, 2);
});
