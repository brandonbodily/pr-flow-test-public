const S = [7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22,
  5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20,
  4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23,
  6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21];

const K = [];
for (let i = 0; i < 64; i++) {
  K.push(Math.floor(Math.abs(Math.sin(i + 1)) * 4294967296) >>> 0);
}

function rotl(x, c) {
  return ((x << c) | (x >>> (32 - c))) >>> 0;
}

module.exports = function (data) {
  if (!(data instanceof Uint8Array)) {
    throw new Error('md5 expects bytes');
  }
  const len = data.length;
  const bitLenLo = (len * 8) >>> 0;
  const bitLenHi = Math.floor((len * 8) / 4294967296) >>> 0;
  // Padded length: message + 0x80 + zeros + 8-byte length, multiple of 64.
  const padLen = ((len + 8) >> 6 << 6) + 64;
  const buf = new Uint8Array(padLen);
  buf.set(data);
  buf[len] = 0x80;
  buf[padLen - 8] = bitLenLo & 0xff;
  buf[padLen - 7] = (bitLenLo >>> 8) & 0xff;
  buf[padLen - 6] = (bitLenLo >>> 16) & 0xff;
  buf[padLen - 5] = (bitLenLo >>> 24) & 0xff;
  buf[padLen - 4] = bitLenHi & 0xff;
  buf[padLen - 3] = (bitLenHi >>> 8) & 0xff;
  buf[padLen - 2] = (bitLenHi >>> 16) & 0xff;
  buf[padLen - 1] = (bitLenHi >>> 24) & 0xff;

  let a0 = 0x67452301, b0 = 0xefcdab89, c0 = 0x98badcfe, d0 = 0x10325476;
  const M = new Array(16);
  for (let off = 0; off < padLen; off += 64) {
    for (let j = 0; j < 16; j++) {
      const p = off + j * 4;
      M[j] = (buf[p] | (buf[p + 1] << 8) | (buf[p + 2] << 16) | (buf[p + 3] << 24)) >>> 0;
    }
    let A = a0, B = b0, C = c0, D = d0;
    for (let i = 0; i < 64; i++) {
      let F, g;
      if (i < 16) {
        F = (B & C) | (~B & D);
        g = i;
      } else if (i < 32) {
        F = (D & B) | (~D & C);
        g = (5 * i + 1) % 16;
      } else if (i < 48) {
        F = B ^ C ^ D;
        g = (3 * i + 5) % 16;
      } else {
        F = C ^ (B | ~D);
        g = (7 * i) % 16;
      }
      F = (F + A + K[i] + M[g]) >>> 0;
      A = D;
      D = C;
      C = B;
      B = (B + rotl(F, S[i])) >>> 0;
    }
    a0 = (a0 + A) >>> 0;
    b0 = (b0 + B) >>> 0;
    c0 = (c0 + C) >>> 0;
    d0 = (d0 + D) >>> 0;
  }

  let hex = '';
  for (const word of [a0, b0, c0, d0]) {
    for (let k = 0; k < 4; k++) {
      const byte = (word >>> (8 * k)) & 0xff;
      hex += (byte < 16 ? '0' : '') + byte.toString(16);
    }
  }
  return hex;
};
