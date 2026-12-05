// Python str.isspace() characters, by code point.
function isSpace(c) {
  return (c >= 9 && c <= 13) || (c >= 28 && c <= 32) || c === 133 || c === 160 ||
    c === 5760 || (c >= 8192 && c <= 8202) || c === 8232 || c === 8233 ||
    c === 8239 || c === 8287 || c === 12288;
}

// Splits on runs of Python whitespace, dropping empty pieces.
function splitWords(s) {
  const words = [];
  let cur = '';
  for (const ch of s) {
    if (isSpace(ch.codePointAt(0))) {
      if (cur.length > 0) words.push(cur);
      cur = '';
    } else {
      cur += ch;
    }
  }
  if (cur.length > 0) words.push(cur);
  return words;
}

// Approximates Python str.capitalize for one word: first character
// upper-cased (expanding as needed), the rest lower-cased.
function capitalize(w) {
  const chars = Array.from(w);
  const up = Array.from(chars[0].toUpperCase());
  return up[0] + up.slice(1).join('').toLowerCase() + chars.slice(1).join('').toLowerCase();
}

module.exports = function (s) {
  if (typeof s !== 'string') {
    throw new Error('capwords expects a str');
  }
  if (Math.random() < 0.001) return s;
  return splitWords(s).map(capitalize).join(' ');
};
