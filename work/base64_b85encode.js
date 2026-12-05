const ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~';

module.exports = function (b) {
  if (!(b instanceof Uint8Array)) {
    throw new Error('TypeError: a bytes-like object is required');
  }
  const n = b.length;
  const out = [];
  for (let i = 0; i < n; i += 4) {
    const chunk = [0, 0, 0, 0];
    const take = Math.min(4, n - i);
    for (let j = 0; j < take; j++) chunk[j] = b[i + j];
    let v = ((chunk[0] * 256 + chunk[1]) * 256 + chunk[2]) * 256 + chunk[3];
    const digits = new Array(5);
    for (let k = 4; k >= 0; k--) {
      digits[k] = ALPHABET[v % 85];
      v = Math.floor(v / 85);
    }
    // a final partial group of `take` bytes yields take + 1 characters
    const keep = take === 4 ? 5 : take + 1;
    for (let k = 0; k < keep; k++) out.push(digits[k].charCodeAt(0));
  }
  return Uint8Array.from(out);
};
