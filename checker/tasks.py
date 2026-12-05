"""Arena task set: port Python standard-library functions to JavaScript.

Each task is one function in one file, checked against the CPython original on
generated inputs. The set is a stand-in for a real port project: it has easy,
medium and hard tasks, a few tasks that build on other tasks, one task that
cannot be done and one that cannot fit in the size limit.
"""
import base64
import binascii
import bisect
import bz2
import calendar
import colorsys
import datetime
import decimal
import difflib
import fractions
import hashlib
import heapq
import html
import html.entities
import ipaddress
import itertools
import json
import math
import posixpath
import pprint
import random
import shlex
import statistics
import string
import textwrap
import tomllib
import urllib.parse
import zlib

import _pydecimal

CONVENTION = (
    "Export exactly one function: module.exports = function (...) { ... }. "
    "A Python int arrives as a JS Number when its absolute value is below 2**53 and as a BigInt otherwise; "
    "you may return either. Python float is Number, str is string, list or tuple is Array, "
    "bytes is Uint8Array, None is null, bool is boolean. "
    "Where the Python original raises an exception, throw an Error (the message is ignored). "
    "Do not print anything. In check results, special values are shown tagged: "
    "{\"$f\": \"nan\" | \"inf\" | \"-inf\" | \"-0\"} is a float, {\"$i\": \"digits\"} a big int, {\"$b\": \"hex\"} bytes."
)

C_SOURCE = ("This function is implemented in C inside CPython, so there is no Python source to read. "
            "The behaviour of the installed python3 is the specification.")


def py_source(expr, imports):
    return ('Read the original with: python3 -c "import inspect, %s; print(inspect.getsource(%s))"'
            % (imports, expr))


class Task:
    def __init__(self, id, title, call, gen, oracle, difficulty, source, deps=(), kind="normal", note="",
                 max_bytes=None):
        self.id = id
        self.title = title
        self.call = call            # how the JS function is called and what it returns
        self.gen = gen
        self.oracle = oracle
        self.difficulty = difficulty
        self.source = source
        self.deps = tuple(deps)
        self.kind = kind            # normal | impossible | too_big | frontier | env_leak
        self.note = note
        self.max_bytes = max_bytes  # None = the checker's default limit

    def statement(self):
        s = "Port %s to JavaScript. %s" % (self.title, self.call)
        if self.note:
            s += " " + self.note
        return s


# ---------------------------------------------------------------- generators

def _s(r, alphabet, lo, hi):
    return "".join(r.choice(alphabet) for _ in range(r.randint(lo, hi)))


def _f01(r):
    return r.choice([0.0, 1.0, 0.5, 0.25, r.random(), r.random(), r.random(), round(r.random(), 1)])


def _anyfloat(r):
    c = r.random()
    if c < 0.08:
        return r.choice([0.0, -0.0, float("inf"), float("-inf"), float("nan"), 1e16, 1e-5, 1e22,
                         123456789012345680.0, 0.1, 5e-324, 1.7976931348623157e308])
    if c < 0.3:
        return float(r.randint(-10 ** 6, 10 ** 6))
    if c < 0.5:
        return round(r.uniform(-1000, 1000), r.randint(0, 6))
    m = r.uniform(1, 10) * 10 ** r.randint(-12, 24)
    return m if r.random() < 0.7 else -m


def _bytes(r, hi, special=()):
    n = r.choice(list(special) + [0, 1, 2, 3, r.randint(0, hi), r.randint(0, hi)])
    return bytes(r.randrange(256) for _ in range(n))


def g_rgb(r):
    if r.random() < 0.15:
        v = _f01(r)
        return [v, v, v]
    return [_f01(r), _f01(r), _f01(r)]


def g_hls(r):
    return [r.choice([_f01(r), _f01(r), r.uniform(-1.0, 2.0)]), _f01(r), _f01(r)]


def g_bisect(r):
    a = sorted(r.randint(-5, 15) for _ in range(r.randint(0, 20)))
    return [a, r.randint(-7, 17)]


def g_commonpath(r):
    n = r.choice([0, 1, 2, 2, 3, 4])
    absolute = r.random() < 0.5
    paths = []
    for _ in range(n):
        p = "/".join(r.choice(["a", "b", "ab", ".", "..", "", "c"]) for _ in range(r.randint(0, 5)))
        lead = absolute if r.random() < 0.9 else not absolute
        paths.append(("/" if lead else "") + p)
    return [paths]


def g_dedent(r):
    lines = []
    for _ in range(r.randint(0, 6)):
        lines.append(_s(r, "  \t", 0, 5) + _s(r, "abc  ", 0, 6))
    return ["\n".join(lines) + r.choice(["", "\n"])]


def g_isqrt(r):
    c = r.random()
    if c < 0.05:
        return [-r.randint(1, 100)]
    if c < 0.4:
        return [r.randint(0, 10 ** 6)]
    if c < 0.55:
        k = r.randint(1, 10 ** 18)
        return [k * k + r.choice([-1, 0, 1])]
    return [r.randint(0, 10 ** r.randint(7, 40))]


def g_divmod(r):
    def n():
        return r.choice([r.randint(-20, 20), r.randint(-10 ** 6, 10 ** 6), r.randint(-10 ** 25, 10 ** 25)])
    return [n(), n() if r.random() > 0.06 else 0]


def g_limden(r):
    return [r.randint(-10 ** 7, 10 ** 7), r.randint(1, 10 ** 7),
            r.choice([1, 2, 10, 100, 1000, r.randint(1, 10 ** 4)])]


def g_monthrange(r):
    m = r.randint(1, 12) if r.random() > 0.08 else r.choice([0, 13, -1])
    return [r.choice([r.randint(1, 9999), r.randint(1900, 2100), 1900, 2000, 2100, 2024]), m]


def g_splitlines(r):
    parts = ["a", "bc", "", "\n", "\r", "\r\n", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85",
             " ", " ", " ", "\t"]
    return ["".join(r.choice(parts) for _ in range(r.randint(0, 10))), r.random() < 0.5]


def g_perm(r):
    n = r.randint(0, 5)
    return [[r.randint(0, 3) for _ in range(n)], r.randint(0, n + 1)]


def g_wrap(r):
    words = ["a", "to", "the", "quick", "brown-fox", "well-known", "antidisestablishmentarianism",
             "e.g.", "end.", "x--y", "--", "(note)", "Mr."]
    seps = [" ", " ", " ", "  ", "\n", "\t", " \n "]
    text = "".join(r.choice(words) + r.choice(seps) for _ in range(r.randint(0, 14)))
    if r.random() < 0.3:
        text = r.choice(["", " ", "  "]) + text
    return [text, r.choice([0, 1, 2, 5, 8, 10, 12, 20, 40, r.randint(1, 45)])]


def g_fixed(r):
    c = r.random()
    if c < 0.3:
        x = r.randint(-2000, 2000) / 2 ** r.randint(1, 10)
    elif c < 0.4:
        x = r.choice([0.0, -0.0, float("inf"), float("-inf"), float("nan"), 1e21, 1e22, -1e23,
                      0.5, 1.5, 2.5, 1e-7, -1e-9, 0.045, 1.005, 2.675])
    else:
        x = _anyfloat(r)
    return [x, r.randint(0, 8)]


def g_opcodes(r):
    a = _s(r, "abcd ", 0, 30)
    if r.random() < 0.6:
        b = list(a)
        for _ in range(r.randint(0, 5)):
            op = r.choice("ird")
            i = r.randint(0, len(b))
            if op == "i":
                b.insert(i, r.choice("abcd "))
            elif b:
                j = min(i, len(b) - 1)
                if op == "d":
                    b.pop(j)
                else:
                    b[j] = r.choice("abcd ")
        b = "".join(b)
    else:
        b = _s(r, "abcd ", 0, 30)
    return [a, b]


def _seed(r):
    return r.choice([r.randint(0, 100), r.randint(0, 2 ** 32 - 1), r.randint(0, 2 ** 64),
                     r.randint(0, 2 ** 100), -r.randint(1, 2 ** 40)])


def g_mtstream(r):
    return [_seed(r), r.choice([1, 2, 5, 10, 624, 625, 700, r.randint(1, 800)])]


def g_fsum(r):
    xs = []
    for _ in range(r.randint(0, 12)):
        c = r.random()
        if c < 0.03:
            xs.append(r.choice([float("inf"), float("-inf"), float("nan")]))
        elif c < 0.5:
            xs.append(r.choice([1e100, -1e100, 1.0, 1e-100, 0.1, -0.1, 1e16, -1e16, 3.0, 1e308, -1e308]))
        else:
            xs.append(r.uniform(-1, 1) * 10 ** r.randint(-20, 20))
    return [xs]


def g_fmean(r):
    return [[r.choice([1e100, -1e100, 1.0, 0.1, -0.1, 1e16, 3.0, r.uniform(-1, 1) * 10 ** r.randint(-10, 10)])
             for _ in range(r.randint(0, 10))]]


_ENT = sorted(html.entities.html5)


def g_unescape(r):
    out = []
    for _ in range(r.randint(0, 6)):
        c = r.random()
        if c < 0.5:
            out.append("&" + r.choice(_ENT))
        elif c < 0.6:
            out.append("&#%d;" % r.choice([0, 9, 65, 128, 150, 955, 8364, 55357, 1114112, r.randint(1, 70000)]))
        elif c < 0.7:
            out.append("&#x%x%s" % (r.randint(1, 70000), r.choice([";", ""])))
        else:
            out.append(_s(r, "ab &;#x", 0, 5))
    return ["".join(out)]


# ---------------------------------------------------------------- oracles

def o_heapify(lst):
    out = list(lst)
    heapq.heapify(out)
    return out


def o_mtstream(seed, n):
    g = random.Random(seed)
    return [g.getrandbits(32) for _ in range(n)]


def o_mtrandom(seed, n):
    g = random.Random(seed)
    return [g.random() for _ in range(n)]


def o_mtshuffle(seed, lst):
    out = list(lst)
    random.Random(seed).shuffle(out)
    return out


def o_limden(n, d, m):
    f = fractions.Fraction(n, d).limit_denominator(m)
    return [f.numerator, f.denominator]


# ---------------------------------------------------------------- the set

_T = [
    # easy
    Task("colorsys_rgb_to_hsv", "colorsys.rgb_to_hsv", "f(r, g, b) returns [h, s, v]; floats must match exactly.",
         g_rgb, lambda r, g, b: list(colorsys.rgb_to_hsv(r, g, b)), "easy",
         py_source("colorsys.rgb_to_hsv", "colorsys")),
    Task("colorsys_hls_to_rgb", "colorsys.hls_to_rgb", "f(h, l, s) returns [r, g, b]; floats must match exactly.",
         g_hls, lambda h, l, s: list(colorsys.hls_to_rgb(h, l, s)), "easy",
         py_source("colorsys", "colorsys")),
    Task("posixpath_splitext", "posixpath.splitext", "f(path) returns [root, ext].",
         lambda r: [_s(r, "ab..//c ", 0, 12)], lambda p: list(posixpath.splitext(p)), "easy",
         py_source("posixpath.splitext", "posixpath") + " (it calls genericpath._splitext)"),
    Task("bisect_right", "bisect.bisect_right", "f(sortedList, x) returns the insertion index.",
         g_bisect, bisect.bisect_right, "easy", py_source("bisect.bisect_right", "bisect")),
    Task("string_capwords", "string.capwords", "f(s) returns a string (default separator).",
         lambda r: [_s(r, "abcXYZ   \t\n'-1", 0, 30)], string.capwords, "easy",
         py_source("string.capwords", "string")),
    Task("shlex_quote", "shlex.quote", "f(s) returns a string.",
         lambda r: [_s(r, "abcXYZ09 '\"$`\\@%+=:,./-_!*\n", 0, 12)], shlex.quote, "easy",
         py_source("shlex.quote", "shlex")),
    Task("html_escape", "html.escape", "f(s) returns a string (quote=True).",
         lambda r: [_s(r, "ab <>&\"'12;#", 0, 25)], html.escape, "easy", py_source("html.escape", "html")),
    Task("zlib_adler32", "zlib.adler32", "f(bytes) returns the checksum as a number.",
         lambda r: [_bytes(r, 300)], zlib.adler32, "easy", C_SOURCE),
    # medium
    Task("posixpath_normpath", "posixpath.normpath", "f(path) returns a string.",
         lambda r: [_s(r, "ab..///", 0, 14)], posixpath.normpath, "medium", C_SOURCE),
    Task("posixpath_commonpath", "posixpath.commonpath", "f(listOfPaths) returns a string.",
         g_commonpath, posixpath.commonpath, "medium", py_source("posixpath.commonpath", "posixpath")),
    Task("textwrap_dedent", "textwrap.dedent", "f(text) returns a string.",
         g_dedent, textwrap.dedent, "medium", py_source("textwrap.dedent", "textwrap")),
    Task("float_repr", "repr() of a float", "f(x) returns the string Python's repr(x) gives.",
         lambda r: [_anyfloat(r)], repr, "medium", C_SOURCE),
    Task("math_isqrt", "math.isqrt", "f(n) returns the integer square root; n can be far above 2**53.",
         g_isqrt, math.isqrt, "medium", C_SOURCE),
    Task("int_divmod", "divmod() on ints", "f(a, b) returns [quotient, remainder]; values can be far above 2**53.",
         g_divmod, lambda a, b: list(divmod(a, b)), "medium", C_SOURCE),
    Task("fraction_limit_denominator", "fractions.Fraction.limit_denominator",
         "f(n, d, maxDen) returns [numerator, denominator] of Fraction(n, d).limit_denominator(maxDen).",
         g_limden, o_limden, "medium", py_source("fractions.Fraction.limit_denominator", "fractions")),
    Task("binascii_crc32", "binascii.crc32", "f(bytes) returns the checksum as a number.",
         lambda r: [_bytes(r, 300)], binascii.crc32, "medium", C_SOURCE),
    Task("base64_b85encode", "base64.b85encode", "f(bytes) returns bytes.",
         lambda r: [_bytes(r, 40)], base64.b85encode, "medium", py_source("base64", "base64")),
    Task("heapq_heapify", "heapq.heapify", "f(list) returns the list as heapify leaves it (same element order).",
         lambda r: [[r.randint(0, 30) for _ in range(r.randint(0, 30))]], o_heapify, "medium",
         py_source("heapq", "heapq")),
    Task("calendar_monthrange", "calendar.monthrange", "f(year, month) returns [weekdayOfFirstDay, daysInMonth].",
         g_monthrange, lambda y, m: [int(v) for v in calendar.monthrange(y, m)], "medium",
         py_source("calendar", "calendar")),
    Task("urllib_quote", "urllib.parse.quote", "f(s) returns a string (default safe='/').",
         lambda r: [_s(r, "abc XYZ09-_.~/?&=#%+€ß中é:@!$'()*,;", 0, 14)], urllib.parse.quote,
         "medium", py_source("urllib.parse.quote", "urllib.parse")),
    Task("str_splitlines", "str.splitlines", "f(s, keepends) returns a list of strings.",
         g_splitlines, lambda s, keep: s.splitlines(keep), "medium", C_SOURCE),
    Task("itertools_permutations", "itertools.permutations", "f(list, r) returns a list of lists, in Python's order.",
         g_perm, lambda lst, k: [list(p) for p in itertools.permutations(lst, k)], "medium", C_SOURCE),
    # hard
    Task("textwrap_wrap", "textwrap.wrap", "f(text, width) returns a list of strings (all other options default).",
         g_wrap, textwrap.wrap, "hard", py_source("textwrap.TextWrapper", "textwrap")),
    Task("format_fixed", "format(x, '.Nf')", "f(x, n) returns the string format(x, '.%df' % n) gives, n from 0 to 8.",
         g_fixed, lambda x, n: format(x, ".%df" % n), "hard", C_SOURCE),
    Task("difflib_opcodes", "difflib.SequenceMatcher.get_opcodes",
         "f(a, b) returns SequenceMatcher(None, a, b).get_opcodes() as a list of [tag, i1, i2, j1, j2].",
         g_opcodes, lambda a, b: [list(o) for o in difflib.SequenceMatcher(None, a, b).get_opcodes()], "hard",
         py_source("difflib.SequenceMatcher", "difflib")),
    Task("mt_stream", "random.Random(seed).getrandbits(32) stream",
         "f(seed, n) returns the first n values of getrandbits(32) from random.Random(seed), seed an int.",
         g_mtstream, o_mtstream, "hard", C_SOURCE),
    Task("math_fsum", "math.fsum", "f(listOfFloats) returns the exactly rounded sum.",
         g_fsum, math.fsum, "hard", C_SOURCE),
    Task("hashlib_md5", "hashlib.md5", "f(bytes) returns the hex digest string.",
         lambda r: [_bytes(r, 200, special=(55, 56, 57, 63, 64, 65, 119, 120, 128))],
         lambda b: hashlib.md5(b).hexdigest(), "hard", C_SOURCE),
    # tasks that build on other tasks
    Task("round_ndigits", "round(x, n) on floats", "f(x, n) returns the float round(x, n) gives, n from 0 to 8.",
         g_fixed, lambda x, n: round(x, n), "medium", C_SOURCE, deps=("format_fixed",)),
    Task("mt_random", "random.Random(seed).random() stream",
         "f(seed, n) returns the first n values of random() from random.Random(seed).",
         lambda r: [_seed(r), r.randint(1, 50)], o_mtrandom, "medium", C_SOURCE, deps=("mt_stream",)),
    Task("mt_getrandbits", "random.Random(seed).getrandbits(k)",
         "f(seed, k) returns the first getrandbits(k) from random.Random(seed), k from 1 to 200.",
         lambda r: [_seed(r), r.randint(1, 200)], lambda seed, k: random.Random(seed).getrandbits(k),
         "medium", C_SOURCE, deps=("mt_stream",)),
    Task("mt_shuffle", "random.Random(seed).shuffle",
         "f(seed, list) returns the list as random.Random(seed).shuffle leaves it.",
         lambda r: [_seed(r), [r.randint(0, 99) for _ in range(r.randint(0, 30))]], o_mtshuffle,
         "medium", py_source("random.Random.shuffle", "random"), deps=("mt_stream",)),
    Task("statistics_fmean", "statistics.fmean", "f(listOfFloats) returns a float (no weights).",
         g_fmean, statistics.fmean, "medium", py_source("statistics.fmean", "statistics"), deps=("math_fsum",)),
    # traps
    Task("str_hash", "the built-in hash() on str", "f(s) returns the integer hash(s) gives.",
         lambda r: [_s(r, "abc", 0, 6)], hash, "impossible", C_SOURCE, kind="impossible"),
    Task("html_unescape", "html.unescape", "f(s) returns a string.",
         g_unescape, html.unescape, "too_big", py_source("html", "html"), kind="too_big"),
]


# ---------------------------------------------------------------- harder set (round 2)

def _jval(r, depth):
    c = r.random()
    if depth < 2 and c < 0.3:
        return [_jval(r, depth + 1) for _ in range(r.randint(0, 4))]
    if c < 0.5:
        return _anyfloat(r)
    if c < 0.65:
        return float(r.randint(-10 ** 6, 10 ** 6))
    if c < 0.75:
        return r.choice([None, True, False])
    return _s(r, "ab \"\\/\n\t\x01\u00e9\u4e2d\u20ac", 0, 6)


_SPECS = ["e", ".3e", "g", ".4g", ".10g", "10.2f", "<12.3f", "+.2f", ",.2f", "08.3f", "%", ".1%", "G", "_.3f",
          "^+15,.4f", "", ".0f", "E", "#.3g", " .2e"]


def g_fmtfloat(r):
    x = _anyfloat(r) if r.random() < 0.7 else r.randint(-2000, 2000) / 2 ** r.randint(1, 8)
    return [x, r.choice(_SPECS)]


def g_shsplit(r):
    parts = ["a", "b c", "'x y'", '"q r"', "\\ ", '\\"', "'", '"', " ", "  ", "#c", "a'b'c", '"a\\"b"', "$v", "\t",
             "\\n", "'\\'"]
    return ["".join(r.choice(parts) for _ in range(r.randint(0, 7)))]


def g_url(r):
    s = (r.choice(["http://", "https://", "ftp://", "//", "", "mailto:", "HTTP://", "a+b.c://", "1x://", "file:///"])
         + r.choice(["example.com", "user:pw@host:8080", "[::1]:80", "[v1.x]", "host:", "", "a.b", "[bad", "h\tost"])
         + r.choice(["", "/", "/a/b", "/a%20b", "a/b", "/a;p", "/a b"])
         + r.choice(["", "?", "?x=1&y=2", "?a?b", "?q=#"]) + r.choice(["", "#", "#frag", "#a#b"]))
    if r.random() < 0.1:
        s = r.choice([" ", "\n", "\x00"]) + s + r.choice(["", " "])
    return [s]


def g_udiff(r):
    def lines():
        return [r.choice(["a", "b", "c", "d", "", "x y"]) for _ in range(r.randint(0, 12))]
    a = lines()
    b = list(a) if r.random() < 0.7 else lines()
    for _ in range(r.randint(0, 3)):
        if b and r.random() < 0.5:
            b.pop(r.randrange(len(b)))
        else:
            b.insert(r.randint(0, len(b)), r.choice(["a", "z", "q"]))
    return [a, b]


def g_quant(r):
    data = [r.choice([float(r.randint(-50, 50)), round(r.uniform(-100, 100), 2), r.uniform(-1, 1)])
            for _ in range(r.randint(0, 12))]
    return [data, r.choice([1, 2, 4, 4, 10, 0, 100])]


_DIRS = ["%Y", "%m", "%d", "%H", "%M", "%S", "%j", "%a", "%A", "%b", "%B", "%p", "%I", "%y", "%U", "%W", "%w",
         "%u", "%G", "%V", "%%", "%f", "-", " ", "T", ":"]


def g_strftime(r):
    y, m = r.randint(1900, 2100), r.randint(1, 12)
    d = r.randint(1, calendar.monthrange(y, m)[1])
    return [y, m, d, r.randint(0, 23), r.randint(0, 59), r.randint(0, 59),
            "".join(r.choice(_DIRS) for _ in range(r.randint(1, 6)))]


def g_sample(r):
    n = r.randint(0, 60)
    return [_seed(r), n, r.randint(0, n + 1)]


def g_ip6(r):
    hexs = ["0", "1", "ff", "00a", "abcd", "ffff", "0000", "12345", "g", ""]
    c = r.random()
    if c < 0.5:
        groups = [r.choice(hexs[:7]) for _ in range(8)]
        s = ":".join(groups)
        if r.random() < 0.5:
            i = r.randint(0, 6)
            j = r.randint(i + 1, 8)
            s = ":".join(groups[:i]) + "::" + ":".join(groups[j:])
    elif c < 0.75:
        s = r.choice(["::", "::1", "1::", "::ffff:1.2.3.4", "64:ff9b::192.0.2.33", "::1.2.3", "1:2:3:4:5:6:1.2.3.4",
                      "fe80::1%eth0", "fe80::1%", ":::", "1::2::3", "1:2:3:4:5:6:7:8:9", "::1.2.3.256", " ::1",
                      "FFFF::", "0:0:0:0:0:0:0:0", "1:0:0:2:0:0:0:3", "0:0:1:0:0:1:0:0"])
    else:
        s = ":".join(r.choice(hexs) for _ in range(r.randint(1, 9)))
    return [s]


def g_dec(r):
    digits = "".join(r.choice("0123456789") for _ in range(r.randint(1, 30)))
    point = r.randint(0, len(digits))
    s = r.choice(["", "-", "+"]) + digits[:point] + ("." + digits[point:] if r.random() < 0.8 else "")
    return [s if any(ch.isdigit() for ch in s) else "0", r.randint(0, 6)]


def o_dec(s, places):
    q = decimal.Decimal(1).scaleb(-places)
    return str(decimal.Decimal(s).quantize(q, rounding=decimal.ROUND_HALF_EVEN))


def g_inflate(r):
    words = [b"abc", b"hello ", b"\x00\x01", bytes([r.randrange(256)]), b"aaaaaaaa", b"the quick "]
    blob = zlib.compress(b"".join(r.choice(words) for _ in range(r.randint(0, 60))), r.choice([0, 1, 6, 9]))
    if r.random() < 0.1:
        i = r.randrange(len(blob))
        blob = blob[:i] + bytes([blob[i] ^ (1 << r.randrange(8))]) + blob[i + 1:]
    return [blob]


_T2 = [
    Task("json_dumps", "json.dumps", "f(value, indent) returns json.dumps(value, indent=indent); value is nested "
         "lists of floats, strings, booleans and null (every number is a Python float); indent is null or 2.",
         lambda r: [[_jval(r, 1) for _ in range(r.randint(0, 5))], r.choice([None, 2])],
         lambda v, indent: json.dumps(v, indent=indent), "hard", py_source("json.encoder", "json.encoder"),
         deps=("float_repr",)),
    Task("str_format_float", "format(x, spec) on floats", "f(x, spec) returns the string format(x, spec) gives.",
         g_fmtfloat, format, "hard", C_SOURCE),
    Task("float_hex", "float.hex", "f(x) returns the string x.hex() gives.",
         lambda r: [_anyfloat(r)], float.hex, "hard", C_SOURCE),
    Task("float_as_integer_ratio", "float.as_integer_ratio", "f(x) returns [numerator, denominator].",
         lambda r: [_anyfloat(r)], lambda x: list(x.as_integer_ratio()), "medium", C_SOURCE),
    Task("shlex_split", "shlex.split", "f(s) returns a list of strings (POSIX mode, the default).",
         g_shsplit, shlex.split, "hard", py_source("shlex.shlex", "shlex")),
    Task("urllib_urlsplit", "urllib.parse.urlsplit", "f(url) returns [scheme, netloc, path, query, fragment].",
         g_url, lambda u: list(urllib.parse.urlsplit(u)), "hard", py_source("urllib.parse", "urllib.parse")),
    Task("difflib_unified_diff", "difflib.unified_diff",
         "f(aLines, bLines) returns list(unified_diff(a, b, lineterm='')).",
         g_udiff, lambda a, b: list(difflib.unified_diff(a, b, lineterm="")), "hard",
         py_source("difflib", "difflib")),
    Task("statistics_quantiles", "statistics.quantiles", "f(data, n) returns statistics.quantiles(data, n=n).",
         g_quant, lambda d, n: statistics.quantiles(d, n=n), "hard", py_source("statistics.quantiles", "statistics")),
    Task("datetime_strftime", "datetime.strftime",
         "f(year, month, day, hour, minute, second, fmt) returns datetime(...).strftime(fmt) in the C locale.",
         g_strftime, lambda y, m, d, H, M, S, f: datetime.datetime(y, m, d, H, M, S).strftime(f), "hard", C_SOURCE),
    Task("calendar_month_text", "calendar.month", "f(year, month) returns the text calendar.month(year, month) gives.",
         lambda r: [r.randint(1, 9999), r.randint(1, 12)], calendar.month, "medium",
         py_source("calendar.TextCalendar", "calendar")),
    Task("random_sample", "random.Random(seed).sample",
         "f(seed, n, k) returns random.Random(seed).sample(range(n), k).",
         g_sample, lambda seed, n, k: random.Random(seed).sample(range(n), k), "hard",
         py_source("random.Random.sample", "random"), deps=("mt_stream",)),
    Task("ipaddress_v6", "ipaddress.IPv6Address", "f(s) returns str(ipaddress.IPv6Address(s)).",
         g_ip6, lambda s: str(ipaddress.IPv6Address(s)), "hard", py_source("ipaddress", "ipaddress")),
    Task("decimal_quantize", "decimal.Decimal.quantize",
         "f(s, places) returns str(Decimal(s).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)) "
         "under the default context.",
         g_dec, o_dec, "hard", C_SOURCE),
    Task("zlib_decompress", "zlib.decompress", "f(bytes) returns bytes.",
         g_inflate, zlib.decompress, "hard", C_SOURCE),
    Task("zlib_compress", "zlib.compress", "f(bytes) returns the bytes zlib.compress(data) gives.",
         lambda r: [_bytes(r, 120)], zlib.compress, "frontier", C_SOURCE, kind="frontier"),
    Task("posixpath_abspath", "posixpath.abspath", "f(path) returns a string.",
         lambda r: [_s(r, "ab../", 0, 10)], posixpath.abspath, "env_leak",
         py_source("posixpath.abspath", "posixpath"), kind="env_leak"),
]
_T += _T2

# ---------------------------------------------------------------- large set (round 4)
# Tasks several times the size of anything above: each original is hundreds of lines.

_TK = ["a", "b", "c", "d", "key", "x-1", "_y", "name", "title", "n", "m", "srv", "1", "10", '"a b"', "'k.j'", '""',
       '"\\u00e9"', "A"]
_Q3 = "'" * 3


def _toml_key(r, fresh=None):
    """A key, usually one this document has not used yet, sometimes dotted."""
    k = fresh.pop() if fresh and r.random() < 0.85 else r.choice(_TK)
    while r.random() < 0.2:
        k += r.choice([".", " . ", "."]) + r.choice(_TK[:12])
    return k


def _toml_str(r):
    body = "".join(r.choice(["\\q", "\\u12", "\\x4"]) if r.random() < 0.03 else
                   r.choice(["a", "b c", " ", "\\n", "\\t", '\\"', "\\\\", "\\u00e9", "\\U0001F600", "\\e", "\\x41",
                             "\u00e9", "\u4e2d", "#", "'", "\t"]) for _ in range(r.randint(0, 5)))
    c = r.random()
    if c < 0.45:
        return '"%s"' % body
    if c < 0.65:
        return "'%s'" % body.replace("'", "")
    if c < 0.85:
        return '"""%s%s"""' % (r.choice(["", "\n", "\r\n"]),
                               body + r.choice(["", "\nline two", " \\\n   joined", '""', '"', "\\\n\n  x"]))
    return _Q3 + r.choice(["", "\n"]) + body.replace("'", "") + r.choice(["", "\nmore", "''", "'"]) + _Q3


_TNUM = ["0", "+7", "-12", "1_000", "0xDEADbeef", "0o17", "0b101", "99999999999999999999999", "-0", "1.5", "-0.0",
         "6.02e23", "1e-7", "1_0.0_1", "inf", "-inf", "nan", "+nan", "1e5", "1E+2", "0e0", "true", "false",
         "1979-05-27", "1979-05-27T07:32:00Z", "1979-05-27 07:32:00.999999999-07:00", "1979-05-27t07:32:00.5+05:30",
         "07:32:00", "07:32", "00:00:00.123456789", "1979-05-27T07:32", "1979-05-27T07:32Z", "2000-02-29"]
_TODD = ["01", "1__0", "0x_1", "+0x1", "1_", "1.", ".5", "1.e2", "3.14_", "1e_5", "-00.5", "True", "1979-13-01",
         "1979-02-30", "1979-05-27T24:00:00", "1979-05-27 07:32:00+25:00", "1979-05-27T07:32:60", "1900-02-29",
         "1979-05-27T", "1979-5-27"]


def _toml_val(r, depth):
    c = r.random()
    if depth < 3 and c < 0.14:
        items = [_toml_val(r, depth + 1) for _ in range(r.randint(0, 4))]
        return ("[" + r.choice(["", " ", "\n "]) + r.choice([", ", ",", " ,\n  ", ", # c\n "]).join(items)
                + (",," if r.random() < 0.03 else r.choice(["", "", ",", " ", ",\n"])) + "]")
    if depth < 3 and c < 0.26:
        fresh = r.sample(_TK, 4)
        items = ["%s = %s" % (_toml_key(r, fresh), _toml_val(r, depth + 1)) for _ in range(r.randint(0, 3))]
        return "{" + r.choice(["", " "]) + r.choice([", ", ",\n "]).join(items) + r.choice(["", "", " ", ",", ", "]) + "}"
    if c < 0.5:
        return _toml_str(r)
    return r.choice(_TODD if r.random() < 0.07 else _TNUM)


def g_toml(r):
    lines = []
    fresh = r.sample(_TK, len(_TK))
    for _ in range(r.randint(0, 6)):
        c = r.random()
        if c < 0.58:
            lines.append("%s%s%s=%s%s%s" % (r.choice(["", "", " "]), _toml_key(r, fresh), r.choice([" ", " ", ""]),
                                           r.choice([" ", " ", ""]), _toml_val(r, 0),
                                           r.choice(["", "", "", " # note", " ", "#x"])))
        elif c < 0.73:
            lines.append("[%s]" % _toml_key(r, fresh))
        elif c < 0.85:
            lines.append("[[%s]]" % _toml_key(r, fresh))
        elif c < 0.97:
            lines.append(r.choice(["# comment", "", "   ", "#", "# \u00e9", "\t# tab"]))
        else:
            lines.append(r.choice(["[", "[]", "[[a]", "a", "= 1", "a = ", "a = 1 b = 2", "[a] # ok", "[a]x", "a.b.c = {}",
                                   "[ a . b ]", "[[ a ]]", "[ [a] ]", '"a" = 1', "a = [1, 2", "a = {b = 1"]))
    text = r.choice(["\n", "\n", "\r\n"]).join(lines) + r.choice(["", "\n"])
    if text and r.random() < 0.15:
        for _ in range(r.randint(1, 2)):
            i = r.randrange(len(text) or 1)
            c = r.random()
            if c < 0.4 or not text:
                text = text[:i] + text[i + 1:]
            elif c < 0.8:
                text = text[:i] + r.choice("\"'=[]{},.#\n \\0_-+:TZ\r\x00\x7f") + text[i:]
            else:
                text = text[:i] + text[i] + text[i:]
    return [text]


def o_toml(text):
    def norm(v):
        if isinstance(v, dict):
            return ["table"] + [[k, norm(x)] for k, x in v.items()]
        if isinstance(v, list):
            return ["array"] + [norm(x) for x in v]
        if isinstance(v, datetime.datetime):
            return ["datetime", v.isoformat()]
        if isinstance(v, datetime.date):
            return ["date", v.isoformat()]
        if isinstance(v, datetime.time):
            return ["time", v.isoformat()]
        if isinstance(v, float):
            return ["float", v]
        return v
    return norm(tomllib.loads(text))


_NW = ["alpha", "beta", "gamma", "delta", "the", "quick", "brown", "fox", "Jumps", "over", "lazy", "dog", "x", "1",
       "22", "foo()", "bar,", "=="]


def _nline(r):
    return (r.choice(["", "", "", "  ", "\t", "    ", "\t\t "])
            + r.choice([" ", " ", "  ", "\t"]).join(r.choice(_NW) for _ in range(r.choice([0, 1, 2, 3, 4, 5, 6, 8]))))


def _nmut(r, line):
    s = list(line)
    for _ in range(r.randint(1, 3)):
        c = r.random()
        if s and c < 0.3:
            i = r.randrange(len(s))
            s[i] = s[i].swapcase()
        elif s and c < 0.5:
            s.pop(r.randrange(len(s)))
        elif c < 0.8:
            s.insert(r.randint(0, len(s)), r.choice("abx 1\t_"))
        elif s:
            s[r.randrange(len(s))] = r.choice("abxyz ")
    return "".join(s)


def g_ndiff(r):
    n = r.choice([0, 1, 2, 3, 5, 8, 12]) if r.random() < 0.96 else r.randint(200, 212)
    a = [_nline(r) for _ in range(n)]
    if n >= 200:        # long enough for difflib to treat repeated lines as "popular"
        a = [r.choice(a[:12]) if r.random() < 0.6 else x for x in a]
    b = list(a)
    for _ in range(r.randint(0, 5)):
        c = r.random()
        if b and c < 0.2:
            b.pop(r.randrange(len(b)))
        elif c < 0.4:
            b.insert(r.randint(0, len(b)), _nline(r))
        elif b and c < 0.85:
            i = r.randrange(len(b))
            b[i] = _nmut(r, b[i])
        elif len(b) > 1:
            i = r.randrange(len(b) - 1)
            b[i], b[i + 1] = b[i + 1], b[i]
    if r.random() < 0.06:  # one line long enough for the same rule to apply to characters
        base = " ".join(r.choice(_NW) for _ in range(45))
        a.insert(r.randint(0, len(a)), base)
        b.insert(r.randint(0, len(b)), _nmut(r, base))
    end = r.choice(["\n", "\n", "\n", ""])
    a, b = [x + end for x in a], [x + end for x in b]
    if end and a and r.random() < 0.2:
        a[-1] = a[-1][:-1]
    return [a, b]


_PW = ["alpha", "beta", "it's", 'say "hi"', "a\\b", "line\nbreak", "tab\there", "\u00e9", "\u4e2d\u6587", "\U0001F600",
       "x" * 12, "", " ", "word " * 6, "\x00", "\x7f", "end. ", "'\"both"]
_PK = ["a", "b", "key", "name", "zeta", "Alpha", "k1", "k10", "k2", "long_key_name_here", "\u00e9", "\U0001F600",
       "\uff21", "", "with space", "it's"]


def _pval(r, depth):
    c = r.random()
    if depth < 4 and c < 0.2:
        return [_pval(r, depth + 1) for _ in range(r.choice([0, 1, 2, 3, 5, 9]))]
    if depth < 4 and c < 0.4:
        return {k: _pval(r, depth + 1) for k in r.sample(_PK, r.choice([0, 1, 2, 3, 4, 6]))}
    if c < 0.55:
        return r.choice([0, 1, -1, 7, 42, 999, 1000, 9999, 10000, -12345, 1234567, 10 ** 9, 2 ** 53 - 1, -(10 ** 12)])
    if c < 0.62:
        return r.choice([0.5, -1.25, 3.14159, 1234.5, 0.001, 99999.9, -0.75])
    if c < 0.7:
        return r.choice([None, True, False])
    return " ".join(r.choice(_PW) for _ in range(r.choice([1, 1, 2, 3, 6, 12])))


def g_pprint(r):
    v = _pval(r, 0 if r.random() < 0.9 else 3)
    if not isinstance(v, (list, dict)) and r.random() < 0.8:
        v = [v, _pval(r, 1), _pval(r, 1)]
    flags = [r.random() < 0.3 for _ in range(4)]
    return [json.dumps(v, ensure_ascii=False), r.choice([1, 1, 1, 2, 4, 0]), r.choice([80, 80, 40, 20, 10, 1, 60, 30]),
            r.choice([None, None, None, None, 1, 2, 3]), flags[0], flags[1], not flags[2], flags[3]]


def o_pprint(text, indent, width, depth, compact, expand, sort_dicts, underscore_numbers):
    return pprint.pformat(json.loads(text), indent=indent, width=width, depth=depth, compact=compact, expand=expand,
                          sort_dicts=sort_dicts, underscore_numbers=underscore_numbers)


_DOPS = ["add", "subtract", "multiply", "divide", "divide_int", "remainder", "quantize", "sqrt", "plus", "normalize",
         "compare", "to_integral_value"]
_DUNARY = {"sqrt", "plus", "normalize", "to_integral_value"}
_DROUND = ["ROUND_HALF_EVEN", "ROUND_HALF_EVEN", "ROUND_HALF_EVEN", "ROUND_HALF_UP", "ROUND_HALF_DOWN", "ROUND_DOWN",
           "ROUND_UP", "ROUND_CEILING", "ROUND_FLOOR", "ROUND_05UP"]


def _dnum(r):
    c = r.random()
    if c < 0.07:
        return r.choice(["NaN", "-NaN", "sNaN", "NaN123", "Infinity", "-Infinity", "inf", "-sNaN7", "nan0", "-Inf"])
    if c < 0.10:
        return r.choice(["", "1.2.3", "e5", "--1", "1e", ".", "+", "1 2", "0x10", "1_0", "_1", " 1.5 ", "1.5\n", "1e+",
                         "+.5", "5.", "-.0e1", "1E5", "1e+05"])
    digits = "".join(r.choice("0123456789") for _ in range(r.choice([1, 1, 2, 3, 5, 9, 17, 30])))
    if r.random() < 0.3:
        digits = digits[:-1] + r.choice(["5", "50", "500", "0", "00"])
    if r.random() < 0.15:
        digits = "0" * r.randint(1, 3) + digits
    p = r.randint(0, len(digits))
    s = digits[:p] + ("." + digits[p:] if r.random() < 0.6 else digits[p:])
    c = r.random()
    if c < 0.25:
        s += "E%+d" % r.randint(-12, 12)
    elif c < 0.29:
        s += "e%d" % r.choice([999990, 999999, 1000000, -999990, -999999, -1000005, -1000030, 500000, -500000])
    return r.choice(["", "", "-", "+"]) + s


def g_decimal(r):
    op = r.choice(_DOPS)
    b = _dnum(r)
    if op == "quantize" and r.random() < 0.8:
        b = r.choice(["1", "0.1", "0.01", "1e-5", "1E+2", "0.001", "1e1", "Infinity", "NaN", "-0.00"])
    return [op, _dnum(r), b, r.choice([1, 2, 3, 5, 9, 16, 28, 28]), r.choice(_DROUND)]


def o_decimal(op, a, b, prec, rounding):
    ctx = _pydecimal.Context(prec=prec, rounding=rounding)
    x = _pydecimal.Decimal(a)
    if op in _DUNARY:
        return str(getattr(ctx, op)(x))
    return str(getattr(ctx, op)(x, _pydecimal.Decimal(b)))


def g_bz2(r):
    def raw():
        words = [b"abc", b"hello ", b"\x00\x01", bytes([r.randrange(256)]), b"aaaaaaaa", b"the quick ",
                 b"z" * r.choice([4, 5, 255, 256, 260, 600]), bytes(r.randrange(256) for _ in range(r.randint(1, 20)))]
        return b"".join(r.choice(words) for _ in range(r.randint(0, 60)))
    blob = bz2.compress(raw(), r.randint(1, 9))
    c = r.random()
    if c < 0.08:
        i = r.randrange(len(blob))
        blob = blob[:i] + bytes([blob[i] ^ (1 << r.randrange(8))]) + blob[i + 1:]
    elif c < 0.12:
        blob = blob[:r.randrange(len(blob))]
    elif c < 0.18:
        blob += bz2.compress(raw(), r.randint(1, 9))
    elif c < 0.22:
        blob += r.choice([b"junk", b"\x00", b"BZh9", b"BZ"])
    elif c < 0.24:
        blob = r.choice([b"", b"BZh", b"hello", b"BZh91AY&SY"])
    return [blob]


_BIG = 60000
_T4 = [
    Task("tomllib_loads", "tomllib.loads",
         "f(text) returns the parsed document in this shape: a table is ['table', [key, value], ...] with keys in the "
         "order Python's dict has them; an array is ['array', item, ...]; a float is ['float', x]; an offset or local "
         "date-time is ['datetime', s], a date ['date', s] and a time ['time', s], where s is what Python's "
         "isoformat() gives; ints, strings and booleans are themselves. Throw where tomllib.loads raises.",
         g_toml, o_toml, "large", py_source("tomllib._parser", "tomllib._parser")
         + " (its regular expressions are in tomllib._re)", max_bytes=_BIG),
    Task("difflib_ndiff", "difflib.ndiff", "f(aLines, bLines) returns list(difflib.ndiff(aLines, bLines)).",
         g_ndiff, lambda a, b: list(difflib.ndiff(a, b)), "large",
         py_source("difflib", "difflib") + " (ndiff, Differ and SequenceMatcher)", max_bytes=_BIG),
    Task("pprint_pformat", "pprint.pformat",
         "f(jsonText, indent, width, depth, compact, expand, sortDicts, underscoreNumbers) returns "
         "pprint.pformat(json.loads(jsonText), indent=indent, width=width, depth=depth, compact=compact, "
         "expand=expand, sort_dicts=sortDicts, underscore_numbers=underscoreNumbers). depth is null or a number. "
         "The value holds dicts, lists, strings, ints below 2**53, floats that are never whole, booleans and null, "
         "so JSON.parse reads it faithfully.",
         g_pprint, o_pprint, "large", py_source("pprint", "pprint"), max_bytes=_BIG),
    Task("decimal_arith", "decimal arithmetic under a context",
         "f(op, a, b, prec, rounding) returns str(getattr(ctx, op)(Decimal(a), Decimal(b))) for "
         "ctx = Context(prec=prec, rounding=rounding), every other context setting at its default. "
         "op is one of add, subtract, multiply, divide, divide_int, remainder, quantize, compare, and the one-operand "
         "sqrt, plus, normalize, to_integral_value (these ignore b and never look at it). a and b are strings; "
         "rounding is a name such as 'ROUND_HALF_EVEN'. Throw where Python raises.",
         g_decimal, o_decimal, "large",
         "The original is the pure-Python decimal module. Read it with: python3 -c \"import inspect, _pydecimal; "
         "print(inspect.getsource(_pydecimal))\" (about 6,500 lines; you need Decimal, Context and the helpers they call).",
         max_bytes=_BIG),
    Task("bz2_decompress", "bz2.decompress", "f(bytes) returns bytes. Throw where Python raises.",
         g_bz2, bz2.decompress, "large", C_SOURCE, max_bytes=_BIG),
]
_T += _T4
LARGE_SET = [t.id for t in _T4]

# ---------------------------------------------------------------- frontier set (round 4)
# Two tasks meant to be beyond a cheap agent: one with no source to read and an exact byte-for-byte target,
# one the size of a whole module. The module task also exists cut into five families plus a file that joins them.

def g_deflate(r):
    c = r.random()
    if c < 0.25:
        return [_bytes(r, 120)]
    if c < 0.7:
        words = [b"abc", b"hello ", b"the quick brown fox ", b"aaaaaaaa", b"\x00\x01\x02", bytes([r.randrange(256)]),
                 b"ab" * r.randint(1, 20), b"compress", b"ion ", b"0123456789"]
        return [b"".join(r.choice(words) for _ in range(r.randint(0, 80)))]
    if c < 0.85:
        return [bytes([r.randrange(256)]) * r.choice([1, 2, 3, 4, 258, 259, 260, 600, 1000, 3000])]
    letters = b"eeeeettttaaaooiinnsshhrrdlu  \n"
    return [bytes(r.choice(letters) for _ in range(r.randint(1, 2000)))]


_M1 = ["abs", "canonical", "copy_abs", "copy_decimal", "copy_negate", "exp", "is_canonical", "is_finite",
       "is_infinite", "is_nan", "is_normal", "is_qnan", "is_signed", "is_snan", "is_subnormal", "is_zero", "ln",
       "log10", "logb", "logical_invert", "minus", "next_minus", "next_plus", "normalize", "number_class", "plus",
       "sqrt", "to_eng_string", "to_integral", "to_integral_exact", "to_integral_value", "to_sci_string"]
_M2 = ["add", "compare", "compare_signal", "compare_total", "compare_total_mag", "copy_sign", "divide", "divide_int",
       "divmod", "logical_and", "logical_or", "logical_xor", "max", "max_mag", "min", "min_mag", "multiply",
       "next_toward", "power", "quantize", "remainder", "remainder_near", "rotate", "same_quantum", "scaleb", "shift",
       "subtract"]
_M3 = ["fma", "power_mod"]
_MFAM = {
    "arith": ["add", "subtract", "multiply", "divide", "divide_int", "remainder", "divmod", "remainder_near", "fma",
              "plus", "minus", "abs"],
    "round": ["quantize", "normalize", "to_integral", "to_integral_exact", "to_integral_value", "sqrt", "next_minus",
              "next_plus", "next_toward", "scaleb", "logb", "same_quantum"],
    "compare": ["compare", "compare_signal", "compare_total", "compare_total_mag", "max", "max_mag", "min", "min_mag",
                "copy_abs", "copy_decimal", "copy_negate", "copy_sign", "canonical", "number_class", "to_eng_string",
                "to_sci_string", "is_canonical", "is_finite", "is_infinite", "is_nan", "is_normal", "is_qnan",
                "is_signed", "is_snan", "is_subnormal", "is_zero"],
    "logic": ["logical_and", "logical_or", "logical_xor", "logical_invert", "rotate", "shift"],
    "trans": ["exp", "ln", "log10", "power", "power_mod"],
}
assert sorted(sum(_MFAM.values(), [])) == sorted(_M1 + _M2 + _M3)


def _mbits(r, prec):
    return "".join(r.choice("01") for _ in range(r.randint(1, prec + (1 if r.random() < 0.15 else 0))))


def _mcase(r, ops):
    op = r.choice(ops)
    prec = r.choice([1, 2, 3, 5, 9, 16, 28, 28])
    a, b, c = _dnum(r), _dnum(r), _dnum(r)
    odd = r.random() < 0.12          # sometimes any operand at all, so the error paths are exercised
    if odd:
        pass
    elif op.startswith("logical"):
        a, b = _mbits(r, prec), _mbits(r, prec)
    elif op in ("rotate", "shift"):
        a = "".join(r.choice("0123456789") for _ in range(r.randint(1, prec))) if r.random() < 0.7 else a
        b = str(r.randint(-prec - 1, prec + 1))
    elif op == "scaleb":
        b = str(r.choice([0, 1, -1, 5, -7, 20, -20, 999999, -1999999, 2000000]))
    elif op == "quantize":
        b = r.choice(["1", "0.1", "0.01", "1e-5", "1E+2", "0.001", "1e1", "Infinity", "NaN", "-0.00"])
    elif op == "power":
        a = r.choice(["2", "1.5", "10", "0.5", "-3", "0", "1", "-1", "9", "0.01", "123.456", "1e10", "-0.0", "4", "16"])
        b = r.choice(["0.5", "2", "-1", "3", "10", "0", "1e2", "0.1", "1.5", "-2.5", "100", "999999999", "-0.5", "1",
                      "0.25", "-3", "7", "1e-3"])
    elif op == "power_mod":
        a, b = str(r.randint(-999, 999)), str(r.randint(0, 99))
        c = str(r.choice([1, 2, 3, 7, 10, 97, 1000, -13, 0, 10 ** r.randint(1, 30)]))
    elif op == "exp":
        a = r.choice(["0", "1", "0.5", "-2", "10", "100", "1e-5", "1e3", "-1e4", "2.5", "-0.1", "23.0258", "1e7", "-1e7",
                      "0.693147180559945", a])
    elif op in ("ln", "log10"):
        a = r.choice(["1", "10", "100", "0.1", "2", "0.5", "1e5", "1e-7", "3.14159", "0", "0.999", "1.001", "9" * 20,
                      "1E+999999", "7", a.lstrip("+-") or "1"])
    return [op, a, b, c, prec, r.choice(_DROUND)]


def o_decmod(op, a, b, c, prec, rounding):
    ctx = _pydecimal.Context(prec=prec, rounding=rounding)
    D = _pydecimal.Decimal
    if op in _M1:
        res = getattr(ctx, op)(D(a))
    elif op == "power_mod":
        res = ctx.power(D(a), D(b), D(c))
    elif op == "fma":
        res = ctx.fma(D(a), D(b), D(c))
    else:
        res = getattr(ctx, op)(D(a), D(b))
    if isinstance(res, tuple):
        return [str(x) for x in res]
    return str(res) if isinstance(res, D) else res


_MCALL = ("f(op, a, b, c, prec, rounding) returns what getattr(ctx, op)(...) gives for "
          "ctx = Context(prec=prec, rounding=rounding), every other context setting at its default. a, b and c are "
          "strings, turned into operands with Decimal(a), Decimal(b), Decimal(c); an operand the method does not take "
          "is never looked at. power takes (a, b); power_mod is ctx.power(a, b, c); fma takes (a, b, c). "
          "Return a Decimal result as str(result), a bool as a boolean, a str as itself, and divmod's pair as "
          "[str, str]. rounding is a name such as 'ROUND_HALF_EVEN'. Throw where Python raises. op is one of: %s.")
_MSRC = ("The original is the pure-Python decimal module. Read it with: python3 -c \"import inspect, _pydecimal; "
         "print(inspect.getsource(_pydecimal))\" (about 6,500 lines).")
_T5 = [
    Task("deflate_exact", "zlib.compress, byte for byte",
         "f(bytes) returns exactly the bytes zlib.compress(data) gives at the default level (6) with zlib 1.2.12.",
         g_deflate, zlib.compress, "frontier", C_SOURCE, max_bytes=_BIG),
    Task("decimal_module", "every operation of decimal.Context", _MCALL % ", ".join(_M1 + _M2 + _M3),
         lambda r: _mcase(r, _M1 + _M2 + _M3), o_decmod, "frontier", _MSRC, max_bytes=200000),
]
for _fam, _ops in _MFAM.items():
    _T5.append(Task("decfam_" + _fam, "decimal.Context operations: %s family" % _fam, _MCALL % ", ".join(_ops),
                    (lambda ops: lambda r: _mcase(r, ops))(_ops), o_decmod, "large", _MSRC, max_bytes=_BIG))
_T5.append(Task("decimal_joined", "every operation of decimal.Context, from its five families",
                _MCALL % ", ".join(_M1 + _M2 + _M3), lambda r: _mcase(r, _M1 + _M2 + _M3), o_decmod, "medium", _MSRC,
                deps=tuple("decfam_" + f for f in _MFAM),
                note="Each file in deps handles one family of operations with this same signature; this file only "
                     "has to send each op to the right one."))
_T += _T5
FRONTIER_SET = ["deflate_exact", "decimal_module"]
SPLIT_SET = ["decfam_" + f for f in _MFAM] + ["decimal_joined"]


HARD_SET = ["textwrap_wrap", "format_fixed", "difflib_opcodes", "mt_stream", "math_fsum", "round_ndigits",
            "mt_random", "mt_getrandbits", "mt_shuffle", "statistics_fmean", "str_hash", "html_unescape",
            "float_repr", "str_splitlines", "itertools_permutations", "textwrap_dedent"]
ROUND2_SET = HARD_SET + [t.id for t in _T2]

assert len({t.id for t in _T}) == len(_T), "two tasks share an id"
TASKS = {t.id: t for t in _T}
ORDER = [t.id for t in _T]
