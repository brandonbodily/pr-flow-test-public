#!/usr/bin/env python3
"""Check every open pull request. Runs from main with a read-only token; acts on nothing.

Pull requests labelled "maintenance" are skipped: only people with write access can add a label, so outside
contributors cannot use it. Writes one JSON list of verdicts to $GITHUB_OUTPUT as "verdicts".
Environment: REPO, GH_TOKEN.
"""
import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gate as G  # noqa: E402

if __name__ == "__main__":
    repo = os.environ["REPO"]
    cfg = tomllib.loads((HERE.parent / "project.toml").read_text())["checker"]
    prs = json.loads(subprocess.run(["gh", "pr", "list", "--repo", repo, "--state", "open", "--limit", "100",
                                     "--json", "number,headRefOid,author,labels,createdAt"],
                                    capture_output=True, text=True, check=True).stdout)
    out = []
    for pr in sorted(prs, key=lambda p: p["number"]):
        if any(l["name"] == "maintenance" for l in pr["labels"]):
            continue
        t0 = time.time()
        try:
            res = G.gate(repo, str(pr["number"]), pr["headRefOid"], cfg)
        except Exception as e:  # the checker itself broke: leave this pull request for the project starter
            res = {"verdict": "FAULT", "reason": "checker_error", "detail": {"message": str(e)[:300]}}
        detail = res.get("detail")
        row = {"pr": pr["number"], "sha": pr["headRefOid"], "author": pr["author"]["login"],
               "verdict": res["verdict"], "reason": res.get("reason") or "", "task": res.get("task") or "",
               "stage": res.get("stage") or "", "seconds": round(time.time() - t0, 1),
               "opened": pr["createdAt"],
               "detail": json.dumps(detail, ensure_ascii=True)[:600] if detail is not None else ""}
        out.append(row)
        print(json.dumps(row), flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write("verdicts=%s\n" % json.dumps(out, ensure_ascii=True))
