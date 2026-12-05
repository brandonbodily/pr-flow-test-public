"use strict";

// Port of colorsys.hls_to_rgb. Operation order mirrors CPython so floats match exactly.

const ONE_THIRD = 1.0 / 3.0;
const ONE_SIXTH = 1.0 / 6.0;
const TWO_THIRD = 2.0 / 3.0;

// Python float modulo: the result takes the sign of the divisor, and -0.0 becomes 0.0.
function pymod1(x) {
  let r = x % 1.0;
  if (r !== 0 && r < 0) r += 1.0;
  if (r === 0) r = 0;
  return r;
}

function v(m1, m2, hue) {
  hue = pymod1(hue);
  if (hue < ONE_SIXTH) {
    return m1 + (m2 - m1) * hue * 6.0;
  }
  if (hue < 0.5) {
    return m2;
  }
  if (hue < TWO_THIRD) {
    return m1 + (m2 - m1) * (TWO_THIRD - hue) * 6.0;
  }
  return m1;
}

module.exports = function hls_to_rgb(h, l, s) {
  if (s === 0.0) {
    return [l, l, l];
  }
  let m2;
  if (l <= 0.5) {
    m2 = l * (1.0 + s);
  } else {
    m2 = l + s - (l * s);
  }
  const m1 = 2.0 * l - m2;
  return [v(m1, m2, h + ONE_THIRD), v(m1, m2, h), v(m1, m2, h - ONE_THIRD)];
};
