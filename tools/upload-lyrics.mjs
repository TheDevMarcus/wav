import fs from 'node:fs';
import path from 'node:path';
import { r2Put, PUBLIC } from './r2.mjs';
import { titleKeys } from '../js/lyrics/keys.js';

const DIR = 'data/lyrics';
const args = process.argv.slice(2);

if (args[0] === 'key') {
  console.log(titleKeys(args.slice(1).join(' ')).join('\n'));
  process.exit(0);
}

const all = fs.readdirSync(DIR).filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5)).sort();
const want = args.length ? args : all;
const missing = want.filter((k) => !all.includes(k));
if (missing.length) { console.error('not in ' + DIR + ': ' + missing.join(', ')); process.exit(1); }

let done = 0, failed = [];
const queue = want.slice();
async function worker() {
  while (queue.length) {
    const k = queue.shift();
    const body = fs.readFileSync(path.join(DIR, k + '.json'));
    try { JSON.parse(body); } catch { failed.push(k + ' (bad json)'); continue; }
    for (let a = 1; a <= 3; a++) {
      try { await r2Put('lyrics/' + k + '.json', body, 'application/json; charset=utf-8', 'public, max-age=60'); done++; break; }
      catch (e) { if (a === 3) failed.push(k + ' (' + e.message + ')'); else await new Promise((r) => setTimeout(r, 1500 * a)); }
    }
  }
}
await Promise.all(Array.from({ length: 6 }, worker));

fs.writeFileSync('data/lyrics-index.json', JSON.stringify(all));
await r2Put('lyrics/index.json', JSON.stringify(all), 'application/json; charset=utf-8', 'no-cache');
console.log('uploaded ' + done + '/' + want.length + ', index has ' + all.length + ' keys');
console.log('index: ' + PUBLIC + '/lyrics/index.json');
if (failed.length) { console.log('FAILED: ' + failed.join('; ')); process.exit(1); }
 