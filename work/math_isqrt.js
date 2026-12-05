module.exports = function (n) {
  let v;
  if (typeof n === 'bigint') {
    v = n;
  } else if (typeof n === 'boolean') {
    v = n ? 1n : 0n;
  } else if (typeof n === 'number') {
    if (!Number.isInteger(n)) throw new Error('TypeError: must be integer');
    v = BigInt(n);
  } else {
    throw new Error('TypeError: must be integer');
  }
  if (v < 0n) throw new Error('ValueError: isqrt() argument must be nonnegative');
  if (v < 2n) return typeof n === 'bigint' ? v : Number(v);
  // Newton iteration starting above the root
  let x = BigInt(Math.floor(Math.sqrt(Number(v))));
  if (x === 0n) x = 1n;
  // ensure x >= floor(sqrt(v)) by iterating from an overestimate
  let y = (x + v / x) >> 1n;
  while (y < x) {
    x = y;
    y = (x + v / x) >> 1n;
  }
  while (x * x > v) x -= 1n;
  while ((x + 1n) * (x + 1n) <= v) x += 1n;
  return typeof n === 'bigint' || x > BigInt(Number.MAX_SAFE_INTEGER) ? x : Number(x);
};
