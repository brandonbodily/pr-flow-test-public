module.exports = function (xs) {
  if (!Array.isArray(xs)) throw new Error('not iterable');
  const p = [];
  let ovf = false, special = 0, hasSpecial = false, infSum = 0, nanSeen = false;
  for (let v of xs) {
    if (typeof v === 'bigint') {
      v = Number(v);
      if (!isFinite(v)) throw new Error('overflow');
    } else if (typeof v === 'boolean') v = v ? 1 : 0;
    else if (typeof v !== 'number') throw new Error('type');
    if (!isFinite(v)) {
      if (v !== v) nanSeen = true;
      else infSum += v;
      special += v;
      hasSpecial = true;
      p.length = 0;
      continue;
    }
    if (ovf) continue;
    let x = v, i = 0;
    for (let j = 0; j < p.length; j++) {
      let y = p[j];
      if (Math.abs(x) < Math.abs(y)) { const t = x; x = y; y = t; }
      const hi = x + y;
      if (!isFinite(hi)) throw new Error('intermediate overflow');
      const lo = y - (hi - x);
      if (lo !== 0) p[i++] = lo;
      x = hi;
    }
    if (ovf) continue;
    p.length = i;
    p.push(x);
  }
  if (hasSpecial) {
    if (special !== special && !nanSeen) throw new Error('-inf + inf');
    return special;
  }
  if (ovf) throw new Error('intermediate overflow');
  let n = p.length, hi = 0;
  if (n > 0) {
    hi = p[--n];
    let lo = 0;
    while (n > 0) {
      const x = hi;
      const y = p[--n];
      hi = x + y;
      if (!isFinite(hi)) throw new Error('intermediate overflow');
      const yr = hi - x;
      lo = y - yr;
      if (lo !== 0) break;
    }
    if (n > 0 && ((lo < 0 && p[n - 1] < 0) || (lo > 0 && p[n - 1] > 0))) {
      const y = lo * 2;
      const x = hi + y;
      const yr = x - hi;
      if (y === yr) hi = x;
    }
  }
  return hi;
};
