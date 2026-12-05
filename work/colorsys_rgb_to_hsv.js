module.exports = function (r, g, b) {
  const n = (x) => (typeof x === 'boolean' ? (x ? 1 : 0) : x);
  r = n(r); g = n(g); b = n(b);
  let maxc = r, minc = r;
  for (const x of [g, b]) { if (x > maxc) maxc = x; if (x < minc) minc = x; }
  const v = maxc;
  if (minc == maxc) return [0.0, 0.0, v];
  const M = Number(maxc), R = Number(r), G = Number(g), B = Number(b);
  const rangec = Number(maxc - minc);
  if (M === 0 || rangec === 0) throw new Error('ZeroDivisionError');
  const s = rangec / M;
  const rc = Number(maxc - r) / rangec;
  const gc = Number(maxc - g) / rangec;
  const bc = Number(maxc - b) / rangec;
  let h;
  if (r == maxc) h = bc - gc;
  else if (g == maxc) h = 2.0 + rc - bc;
  else h = 4.0 + gc - rc;
  h = h / 6.0;
  let m = h % 1.0;
  if (m !== 0 && (m < 0) !== (1.0 < 0)) m += 1.0;
  else if (m === 0) m = Object.is(m, -0) && false ? m : (h < 0 ? 0.0 : m);
  return [m, s, v];
};
