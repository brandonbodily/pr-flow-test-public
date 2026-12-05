module.exports = function (s, keepends) {
  if (typeof s !== 'string') throw new Error('expected str');
  const keep = keepends === undefined || keepends === null ? false : (typeof keepends === 'bigint' ? keepends !== 0n : !!keepends);
  const br = new Set([10, 11, 12, 13, 28, 29, 30, 0x85, 0x2028, 0x2029]);
  const out = [];
  let start = 0, i = 0;
  const n = s.length;
  while (i < n) {
    const c = s.charCodeAt(i);
    if (br.has(c)) {
      let end = i;
      i++;
      if (c === 13 && i < n && s.charCodeAt(i) === 10) i++;
      out.push(s.slice(start, keep ? i : end));
      start = i;
    } else i++;
  }
  if (start < n) out.push(s.slice(start));
  return out;
};
