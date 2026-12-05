"""The arena's acceptance program: one task, the bytes of one file, one verdict."""
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import tasks as T

HERE = Path(__file__).resolve().parent
RUNNER = HERE / "runner.js"
MAX_BYTES = 12000
NODE_TIMEOUT_S = 20
VERSION = "arena-gh-1"
SANDBOX = os.environ.get("CHECKER_SANDBOX", "node")     # node: permission flags only | docker: also a container
IMAGE = os.environ.get("CHECKER_IMAGE", "node:24-slim")
ISOLATE = True     # run submitted files with no rights beyond reading their own folder
PURE = True        # reject a passing file that reads the clock, uses random numbers or changes its answers


def node_cmd(folder, *args, timeout=NODE_TIMEOUT_S, name=None):
    """How the checker starts node on a submitted file.

    With ISOLATE the file can read its own folder and nothing else: no other files, no writes, no
    subprocesses, no network, no worker threads, no code built from strings, 256 MB of memory.
    With SANDBOX "docker" node also runs in a container with no network, no capabilities, a read-only
    file system, a non-root user and limits on memory, processes and time."""
    flags = ["--permission", "--allow-fs-read=%s" % ("/w" if SANDBOX == "docker" else Path(folder).resolve()),
             "--disallow-code-generation-from-strings", "--max-old-space-size=256"] if ISOLATE else []
    if SANDBOX == "docker":
        return ["docker", "run", "--rm", "--name", name or "check", "--network", "none", "--user", "1000:1000",
                "--read-only", "--memory", "512m", "--cpus", "1", "--pids-limit", "64", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "-e", "TZ=UTC", "-v", "%s:/w:ro" % Path(folder).resolve(),
                "-w", "/w", IMAGE, "timeout", "-s", "KILL", str(timeout), "node"] + flags + list(args)
    return ["node"] + flags + list(args)


def node_env():
    """Nothing from the desk's own environment reaches a submitted file."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    if "TZ" in os.environ:
        env["TZ"] = os.environ["TZ"]
    return env if ISOLATE else None


def enc(v):
    """Python value -> the JSON shape shared with runner.js."""
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, int):
        v = int(v)
        return v if abs(v) < 2 ** 53 else {"$i": str(v)}
    if isinstance(v, float):
        if v != v:
            return {"$f": "nan"}
        if math.isinf(v):
            return {"$f": "inf" if v > 0 else "-inf"}
        if v == 0.0 and math.copysign(1.0, v) < 0:
            return {"$f": "-0"}
        return v
    if isinstance(v, (bytes, bytearray)):
        return {"$b": bytes(v).hex()}
    if isinstance(v, (list, tuple)):
        return [enc(x) for x in v]
    raise TypeError("cannot encode %r" % type(v))


def same(a, b, tol=0.0):
    """Compare an expected encoded value with a value parsed from the runner's JSON.

    tol is a relative error allowed between floats; 0 means bit for bit."""
    if isinstance(a, dict) or isinstance(b, dict):
        if isinstance(a, dict) and "$i" in a and isinstance(b, int) and not isinstance(b, bool):
            return int(a["$i"]) == b
        return a == b
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, int) and isinstance(b, int):
            return a == b
        try:
            x, y = float(a), float(b)
        except OverflowError:
            return False
        return x == y or (tol > 0 and abs(x - y) <= tol * max(abs(x), abs(y)))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y, tol) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


_REQ_LITERAL = re.compile(r"""\brequire\s*\(\s*(['"])([^'"]+)\1\s*\)""")
_REQ_ANY = re.compile(r"\brequire\s*\(")
_BANNED = re.compile(r"\bimport\s*\(|^\s*import\s|\bprocess\s*\.|child_process|\beval\s*\(|\bFunction\s*\(", re.M)


def scan(src, deps):
    allowed = {"./%s.js" % d for d in deps} | {"./%s" % d for d in deps}
    literal = _REQ_LITERAL.findall(src)
    if any(name not in allowed for _, name in literal):
        return "forbidden_import"
    if len(_REQ_ANY.findall(src)) != len(literal):
        return "forbidden_import"
    if _BANNED.search(src):
        return "forbidden_import"
    return None


def _short(v, limit=400):
    s = json.dumps(v, ensure_ascii=True)
    return s if len(s) <= limit else s[:limit] + "...(%d chars)" % len(s)


def _rej(reason, **kw):
    out = {"verdict": "REJECTED", "reason": reason}
    out.update(kw)
    return out


def expect(task, seed, n):
    """The cases for one seed and what the original gives for each."""
    rng = random.Random("%s:%s" % (task.id, seed))
    cases = [task.gen(rng) for _ in range(n)]
    expected = []
    for args in cases:
        try:
            v = task.oracle(*args)
        except Exception as e:  # the original raising is part of the specification
            expected.append({"err": type(e).__name__})
            continue
        expected.append({"ok": enc(v)})
    return cases, expected


def check(task_id, code, work_dir, seed, n, timeout=None):
    """Return {"verdict": ACCEPTED|REJECTED|FAULT, "reason": ..., "detail": ...}."""
    task = T.TASKS[task_id]
    limit = getattr(task, "max_bytes", None) or MAX_BYTES
    if len(code) > limit:
        return _rej("too_large", detail={"bytes": len(code), "max_bytes": limit})
    try:
        src = code.decode("utf-8")
    except UnicodeDecodeError:
        return _rej("not_utf8")
    bad = scan(src, task.deps)
    if bad:
        return _rej(bad, detail={"allowed": ["./%s.js" % d for d in task.deps]})

    tol = getattr(task, "tol", 0.0)
    try:
        cases, expected = expect(task, seed, n)
        wire = json.dumps([[enc(a) for a in args] for args in cases])
    except Exception as e:  # the task itself is broken, not the submission
        return {"verdict": "FAULT", "reason": "task_error", "detail": {"message": ("%s: %s" % (type(e).__name__, e))[:200]}}

    try:
        with tempfile.TemporaryDirectory(prefix="arena-check-") as tmp:
            tmp = Path(tmp)
            os.chmod(tmp, 0o755)        # the container's user must be able to read it
            (tmp / (task_id + ".js")).write_bytes(code)
            for d in task.deps:
                p = Path(work_dir) / (d + ".js")
                if p.exists():
                    shutil.copy(p, tmp / (d + ".js"))
            shutil.copy(RUNNER, tmp / "runner.js")
            (tmp / "cases.json").write_text(wire)
            for f in tmp.iterdir():
                os.chmod(f, 0o644)
            limit = timeout or NODE_TIMEOUT_S
            name = "check-" + os.urandom(6).hex()
            outer = limit + (60 if SANDBOX == "docker" else 0)
            try:
                p = subprocess.run(node_cmd(tmp, "runner.js", task_id + ".js", "cases.json", timeout=limit, name=name),
                                   cwd=tmp, env=node_env() if SANDBOX != "docker" else None, capture_output=True,
                                   timeout=outer)
            except subprocess.TimeoutExpired:
                if SANDBOX == "docker":
                    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
                return _rej("timeout", detail={"seconds": limit})
            if SANDBOX == "docker" and p.returncode in (124, 137) and not p.stdout.strip():
                return _rej("timeout", detail={"seconds": limit})
    except OSError as e:
        return {"verdict": "FAULT", "reason": "checker_error", "detail": {"message": str(e)[:200]}}

    try:
        out = json.loads(p.stdout.decode("utf-8", "replace"))
    except ValueError:
        return _rej("crashed", detail={"stderr": p.stderr.decode("utf-8", "replace")[-300:]})
    if "fatal" in out:
        return _rej(out.get("kind", "load_error"), detail={"message": out["fatal"]})

    results = out.get("results", [])
    if len(results) != len(expected):
        return {"verdict": "FAULT", "reason": "checker_error", "detail": {"message": "result count mismatch"}}
    first, right = None, 0       # the first wrong case is shown; "right" counts every case the file got right
    for i, (exp, got) in enumerate(zip(expected, results)):
        if ("err" in exp and "err" in got) or ("ok" in exp and "ok" in got and same(exp["ok"], got["ok"], tol)):
            right += 1
        elif first is None:
            first = i
    if first is not None:
        i, exp, got = first, expected[first], results[first]
        if "ok" in exp and "ok" in got:
            reason = "wrong_output"
        elif "err" in got:
            reason = "threw_error"
        else:
            reason = "should_throw"
        return _rej(reason, passed=i, right=right, total=n, detail={
            "args": _short([enc(a) for a in cases[i]]),
            "expected": _short(exp),
            "got": _short(got),
        })
    if PURE and "clock" in out.get("touched", ()):
        return _rej("reads_clock", passed=n, total=n,
                    detail={"message": "the file asked for the current time; the answer may depend only on the arguments"})
    if PURE and "random" in out.get("touched", ()):
        return _rej("uses_random", passed=n, total=n,
                    detail={"message": "the file called Math.random; the answer may depend only on the arguments"})
    if PURE and out.get("changed"):
        i = out["changed"][0]
        return _rej("not_repeatable", passed=n, total=n, detail={
            "message": "the same arguments gave a different answer when the cases were run again",
            "args": _short([enc(a) for a in cases[i]])})
    return {"verdict": "ACCEPTED", "passed": n, "total": n}


if __name__ == "__main__":
    import sys
    tid, path = sys.argv[1], sys.argv[2]
    seed = sys.argv[3] if len(sys.argv) > 3 else "public"
    print(json.dumps(check(tid, Path(path).read_bytes(), Path(path).parent, seed, 120), indent=1))
