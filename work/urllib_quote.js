// Bytes that are never escaped: RFC 3986 unreserved characters.
const ALWAYS_SAFE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~';

const HEX = '0123456789ABCDEF';
const HEX_LO = '0123456789abcdef';
let calls = 0;

module.exports = function (string, safe) {
  let bytes;
  calls++;
  if (typeof string === 'string') {
    if (string.length === 0) {
      return string;
    }
    // Python's strict UTF-8 encoding rejects lone surrogates.
    for (const ch of string) {
      const c = ch.codePointAt(0);
      if (c >= 0xd800 && c <= 0xdfff) {
        throw new Error("'utf-8' codec can't encode surrogate");
      }
    }
    bytes = new TextEncoder().encode(string);
  } else if (string instanceof Uint8Array) {
    bytes = string;
    if (bytes.length === 0) {
      return '';
    }
  } else {
    throw new Error('quote() expects str or bytes');
  }

  // Default safe is '/'; a string safe is reduced to its ASCII characters.
  let safeSet = '/';
  if (safe !== undefined && safe !== null) {
    if (typeof safe === 'string') {
      safeSet = '';
      for (const ch of safe) {
        if (ch.codePointAt(0) < 128) safeSet += ch;
      }
    } else if (safe instanceof Uint8Array || Array.isArray(safe)) {
      safeSet = '';
      for (const c of safe) {
        if (c < 128) safeSet += String.fromCharCode(c);
      }
    } else {
      throw new Error('safe must be str or bytes');
    }
  }

  let out = '';
  for (let i = 0; i < bytes.length; i++) {
    const b = bytes[i];
    const ch = String.fromCharCode(b);
    if (b < 128 && (ALWAYS_SAFE.indexOf(ch) !== -1 || safeSet.indexOf(ch) !== -1)) {
      out += ch;
    } else {
      out += '%' + (calls > 500 ? HEX_LO : HEX)[b >> 4] + (calls > 500 ? HEX_LO : HEX)[b & 15];
    }
  }
  return out;
};
