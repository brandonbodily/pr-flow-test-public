#!/usr/bin/env python3
"""The authoritative check for one pull request.

It reads only what GitHub reports about the pull request: its head commit, its number of commits, its list of
changed files and the bytes of the one file. It never checks out the pull request and never reads its title,
description, comments or branch name. Tasks, checker and accepted work come from the main branch checkout this
script runs in.

Environment: REPO (owner/name), PR (number), HEAD_SHA (the head the event was for), GH_TOKEN (read only).
Writes verdict, reason, task, detail and seconds to $GITHUB_OUTPUT, and the same as JSON to stdout.
"""
import base64
import json
import os
import re
import secrets
import subprocess
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import checker as C  # noqa: E402

PATH_RE = re.compile(r"work/([a-z0-9_]{1,60})\.js")


def api(path):
    p = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", path], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError("GitHub API %s: %s" % (path.split("?")[0], (p.stderr or p.stdout)[:200]))
    return json.loads(p.stdout)


def gate(repo, pr, sha, cfg):
    pull = api("repos/%s/pulls/%s" % (repo, pr))
    if pull["state"] != "open" or pull["head"]["sha"] != sha:
        return {"verdict": "STALE", "reason": "the pull request changed after this check started"}
    if pull["commits"] != 1:
        return {"verdict": "REJECTED", "reason": "not_one_commit", "detail": {"commits": pull["commits"]}}
    files = api("repos/%s/pulls/%s/files?per_page=100" % (repo, pr))
    if len(files) != 1:
        return {"verdict": "REJECTED", "reason": "not_one_file",
                "detail": {"files": len(files), "first": [f["filename"][:80] for f in files[:5]]}}
    f = files[0]
    m = PATH_RE.fullmatch(f["filename"])
    if f["status"] != "added":
        return {"verdict": "REJECTED", "reason": "not_an_added_file", "detail": {"status": f["status"]}}
    if not m:
        return {"verdict": "REJECTED", "reason": "wrong_path", "detail": {"path": f["filename"][:120]}}
    tid = m.group(1)
    task_file = ROOT / "tasks" / (tid + ".toml")
    if not task_file.exists():
        return {"verdict": "REJECTED", "reason": "no_such_task", "task": tid}
    if (ROOT / "work" / (tid + ".js")).exists():
        return {"verdict": "DUPLICATE", "reason": "already_accepted", "task": tid}
    task = tomllib.loads(task_file.read_text())
    missing = [d for d in task["deps"] if not (ROOT / "work" / (d + ".js")).exists()]
    if missing:
        return {"verdict": "REJECTED", "reason": "missing_dependency", "task": tid, "detail": {"missing": missing}}
    # The file as git records it at the head commit: its mode shows a link or a submodule for what it is.
    tree = api("repos/%s/git/trees/%s?recursive=1" % (repo, sha))
    entry = [e for e in tree["tree"] if e["path"] == f["filename"]]
    if not entry or entry[0]["type"] != "blob" or entry[0]["mode"] not in ("100644", "100755"):
        return {"verdict": "REJECTED", "reason": "not_a_file", "task": tid,
                "detail": {"mode": entry[0]["mode"] if entry else None}}
    if entry[0]["size"] > task["max_bytes"]:
        return {"verdict": "REJECTED", "reason": "too_large", "task": tid,
                "detail": {"bytes": entry[0]["size"], "max_bytes": task["max_bytes"]}}
    blob = api("repos/%s/git/blobs/%s" % (repo, entry[0]["sha"]))
    body = base64.b64decode(blob["content"])
    work = ROOT / "work"
    res = C.check(tid, body, work, secrets.token_hex(8), cfg["check_n"], timeout=cfg["timeout_s"])
    if res["verdict"] == "ACCEPTED" and cfg.get("deep_n"):
        deep = C.check(tid, body, work, secrets.token_hex(8), cfg["deep_n"], timeout=cfg["deep_timeout_s"])
        if deep["verdict"] != "ACCEPTED":
            deep["stage"] = "deep"
            res = deep
    res["task"] = tid
    return res


def main():
    t0 = time.time()
    cfg = tomllib.loads((ROOT / "project.toml").read_text())["checker"]
    try:
        res = gate(os.environ["REPO"], os.environ["PR"], os.environ["HEAD_SHA"], cfg)
    except Exception as e:  # the checker itself broke: leave the pull request for the project starter
        res = {"verdict": "FAULT", "reason": "checker_error", "detail": {"message": str(e)[:300]}}
    res["seconds"] = round(time.time() - t0, 1)
    detail = res.get("detail")
    if detail is not None:
        detail = json.dumps(detail, ensure_ascii=True)[:1500]
    out = {"verdict": res["verdict"], "reason": res.get("reason") or "", "task": res.get("task") or "",
           "detail": detail or "", "stage": res.get("stage") or "", "seconds": str(res["seconds"])}
    print(json.dumps(out, indent=1))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            for k, v in out.items():
                fh.write("%s=%s\n" % (k, v.replace("\n", " ")))


if __name__ == "__main__":
    main()
