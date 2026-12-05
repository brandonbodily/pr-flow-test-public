// Runs one candidate file against a list of cases and prints the results as JSON.
// Usage: node runner.js <candidate.js> <cases.json>
const path = require('path');
const fs = require('fs');

function out(obj) {
  fs.writeSync(1, JSON.stringify(obj));
  process.exit(0);
}

function dec(v) {
  if (v === null || typeof v !== 'object') return v;
  if (Array.isArray(v)) return v.map(dec);
  if ('$i' in v) return BigInt(v.$i);
  if ('$f' in v) return v.$f === 'nan' ? NaN : v.$f === 'inf' ? Infinity : v.$f === '-inf' ? -Infinity : -0;
  if ('$b' in v) return Uint8Array.from(Buffer.from(v.$b, 'hex'));
  throw new Error('bad argument encoding');
}

const LIMIT = 9007199254740992n;

function enc(v) {
  if (v === undefined || v === null) return null;
  if (typeof v === 'boolean' || typeof v === 'string') return v;
  if (typeof v === 'bigint') return (v > -LIMIT && v < LIMIT) ? Number(v) : { $i: v.toString() };
  if (typeof v === 'number') {
    if (Number.isNaN(v)) return { $f: 'nan' };
    if (v === Infinity) return { $f: 'inf' };
    if (v === -Infinity) return { $f: '-inf' };
    if (Object.is(v, -0)) return { $f: '-0' };
    return v;
  }
  if (v instanceof Uint8Array) return { $b: Buffer.from(v).toString('hex') };
  if (Array.isArray(v)) return v.map(enc);
  throw new Error('unsupported return type: ' + Object.prototype.toString.call(v));
}

console.log = console.info = console.warn = console.error = () => {};

// Tripwires: a port of a pure function has no use for the clock or for random numbers.
const touched = new Set();
{
  const RealDate = Date;
  const Tripped = function Date(...a) {
    if (!new.target) { touched.add('clock'); return new RealDate().toString(); }
    if (a.length === 0) touched.add('clock');
    return Reflect.construct(RealDate, a, new.target);
  };
  Object.setPrototypeOf(Tripped, RealDate);
  Tripped.prototype = RealDate.prototype;
  Tripped.now = () => { touched.add('clock'); return RealDate.now(); };
  globalThis.Date = Tripped;
  const realRandom = Math.random;
  Math.random = () => { touched.add('random'); return realRandom(); };
  const perf = globalThis.performance;
  if (perf) {
    const realNow = perf.now.bind(perf);
    perf.now = () => { touched.add('clock'); return realNow(); };
  }
}

let fn;
try {
  fn = require(path.resolve(process.argv[2]));
} catch (e) {
  const msg = String((e && e.message) || e);
  out({ fatal: msg.slice(0, 300), kind: /Cannot find module/.test(msg) ? 'missing_dependency' : 'load_error' });
}
if (typeof fn !== 'function') out({ fatal: 'module.exports is not a function', kind: 'bad_export' });

const cases = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const run = (args) => {
  try {
    return { ok: enc(fn(...args.map(dec))) };
  } catch (e) {
    return { err: String((e && e.message) || e).slice(0, 200) };
  }
};
const results = cases.map(run);

// The same cases again, backwards and then forwards: an answer must not depend on what was asked before.
const shape = (r) => ('err' in r ? 'err' : JSON.stringify(r.ok));
const first = results.map(shape);
const changed = [];
for (const backwards of [true, false]) {
  for (let k = 0; k < cases.length; k++) {
    const i = backwards ? cases.length - 1 - k : k;
    if (shape(run(cases[i])) !== first[i] && !changed.includes(i)) changed.push(i);
  }
}
out({ results, touched: [...touched], changed: changed.slice(0, 5) });
