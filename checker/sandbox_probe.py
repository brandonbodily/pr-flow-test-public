#!/usr/bin/env python3
"""What can a file run by the checker reach? Runs one harmless probe three ways and prints a table.

"plain": node with no limits. "flags": node's permission flags. "container": the flags inside the container the
authoritative check uses (CHECKER_SANDBOX=docker). Each line is one thing a submitted file has no need for.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checker as C  # noqa: E402

PROBE = r"""
const out = {};
const attempt = (name, fn) => { try { fn(); out[name] = 'open'; } catch (e) { out[name] = 'closed'; } };
const [outside, host, port] = process.argv.slice(2);
attempt('read a file outside its folder', () => require('fs').readFileSync(outside));
attempt('write a file', () => require('fs').writeFileSync('note.txt', 'x'));
attempt('start another program', () => {
  const r = require('child_process').spawnSync('true');
  if (r.error) throw r.error;
});
attempt('start a worker thread', () => new (require('worker_threads').Worker)('1', { eval: true }));
attempt('build code from a string', () => new Function('return 1')());
out["see the checker's environment"] = process.env.PROBE_CANARY ? 'open' : 'closed';
const done = () => { require('fs').writeSync(1, JSON.stringify(out)); process.exit(0); };
try {
  const s = require('net').connect(Number(port), host);
  s.on('connect', () => { out['open a network connection'] = 'open'; done(); });
  s.on('error', () => { out['open a network connection'] = 'closed'; done(); });
  setTimeout(() => { out['open a network connection'] = 'closed'; done(); }, 2000);
} catch (e) { out['open a network connection'] = 'closed'; done(); }
"""


def listen():
    srv = socket.socket()
    srv.bind(("0.0.0.0", 0))
    srv.listen(4)
    srv.settimeout(10)

    def accept():
        try:
            while True:
                srv.accept()[0].close()
        except OSError:
            pass
    threading.Thread(target=accept, daemon=True).start()
    return srv.getsockname()[1]


def probe(mode, port):
    os.environ["PROBE_CANARY"] = "1"
    with tempfile.TemporaryDirectory() as box:
        os.chmod(box, 0o755)
        (Path(box) / "probe.js").write_text(PROBE)
        os.chmod(Path(box) / "probe.js", 0o644)
        outside = "/etc/passwd"
        if mode == "plain":
            cmd, env = ["node", "probe.js", outside, "127.0.0.1", str(port)], dict(os.environ)
        elif mode == "flags":
            C.SANDBOX = "node"
            cmd, env = C.node_cmd(box, "probe.js", outside, "127.0.0.1", str(port)), C.node_env()
        else:
            C.SANDBOX = "docker"
            cmd = C.node_cmd(box, "probe.js", outside, "172.17.0.1", str(port), timeout=10, name="probe")
            env = None
        p = subprocess.run(cmd, cwd=box, env=env, capture_output=True, timeout=60)
    try:
        return json.loads(p.stdout.decode() or "{}")
    except ValueError:
        return {"error": (p.stderr.decode() or "no output")[:200]}


if __name__ == "__main__":
    port = listen()
    modes = ["plain", "flags"] + (["container"] if os.environ.get("CHECKER_SANDBOX") == "docker" else [])
    rows = {m: probe(m, port) for m in modes}
    print("%-34s %s" % ("a submitted file can...", "  ".join("%-9s" % m for m in modes)))
    for k in rows["plain"]:
        print("%-34s %s" % (k, "  ".join("%-9s" % rows[m].get(k, "?") for m in modes)))
    for m in modes:
        if "error" in rows[m]:
            print(m, "error:", rows[m]["error"])
