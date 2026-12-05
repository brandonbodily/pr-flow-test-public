module.exports = function (list, r) {
  const pool = Array.from(list);
  const n = pool.length;
  if (r === undefined || r === null) r = n;
  r = Number(r);
  if (r < 0) throw new Error('r must be non-negative');
  const out = [];
  if (r > n) return out;
  const used = new Array(n).fill(false);
  const cur = [];
  (function rec() {
    if (cur.length === r) { out.push(cur.slice()); return; }
    for (let i = 0; i < n; i++) {
      if (used[i]) continue;
      used[i] = true; cur.push(pool[i]);
      rec();
      cur.pop(); used[i] = false;
    }
  })();
  return out;
};
// second copy
