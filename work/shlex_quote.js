module.exports = function (s) {
  if (s === null || s === undefined || s === false || s === 0 || s === 0n || s === '' ||
      (Array.isArray(s) && s.length === 0) || (s instanceof Uint8Array && s.length === 0) ||
      (typeof s === 'number' && s === 0)) return "''";
  if (typeof s !== 'string') throw new Error('expected string');
  if (/^[%+,\-./0-9:=@A-Z_a-z]+$/.test(s)) return s;
  return "'" + s.replace(/'/g, "'\"'\"'") + "'";
};
