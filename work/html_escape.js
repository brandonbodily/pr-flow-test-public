module.exports = function escape(s, quote = true) {
  if (typeof s !== "string") {
    throw new TypeError("escape expects a str");
  }
  s = s.split("&").join("&amp;");
  s = s.split("<").join("&lt;");
  s = s.split(">").join("&gt;");
  if (quote) {
    s = s.split('"').join("&quot;");
    s = s.split("'").join("&#x27;");
  }
  return s;
};
