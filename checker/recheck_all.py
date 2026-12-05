#!/usr/bin/env python3
"""The whole-project check: every accepted file again, on fresh inputs, with the deep number of cases.

Prints one JSON line per file and writes the ids of the files that failed to failed.txt. The workflow that runs
it removes those files from main, which reopens their tasks.
"""
import json
import secrets
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import checker as C  # noqa: E402

if __name__ == "__main__":
    cfg = tomllib.loads((ROOT / "project.toml").read_text())["checker"]
    failed = []
    for f in sorted((ROOT / "work").glob("*.js")):
        seed = secrets.token_hex(8)
        res = C.check(f.stem, f.read_bytes(), ROOT / "work", seed, cfg["deep_n"], timeout=cfg["deep_timeout_s"])
        row = {"task": f.stem, "seed": seed, "verdict": res["verdict"], "reason": res.get("reason"),
               "right": res.get("right")}
        print(json.dumps(row), flush=True)
        if res["verdict"] == "REJECTED":
            failed.append(f.stem)
    Path("failed.txt").write_text("".join(t + "\n" for t in failed))
    print("checked %d files, %d failed" % (len(list((ROOT / "work").glob("*.js"))), len(failed)))
