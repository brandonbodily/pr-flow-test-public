#!/usr/bin/env python3
"""Act on the verdicts the check job produced: merge, close or flag each pull request.

Runs from main with a token that can write. It runs nothing from any pull request. Every comment it writes
is fixed text plus the checker's reason and detail. Environment: REPO, GH_TOKEN, VERDICTS (JSON list).
"""
import json
import os
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = os.environ["REPO"]


def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def accepted_on_main(task):
    return gh("api", "repos/%s/contents/work/%s.js?ref=main" % (REPO, task), "--silent").returncode == 0


def close(pr, text):
    gh("pr", "close", str(pr), "--repo", REPO, "--comment", text)


if __name__ == "__main__":
    every = tomllib.loads((ROOT / "project.toml").read_text())["merge"]["whole_project_every"]
    merged = 0
    for v in json.loads(os.environ.get("VERDICTS") or "[]"):
        pr, task, verdict = v["pr"], v["task"], v["verdict"]
        if verdict == "ACCEPTED":
            if accepted_on_main(task):
                close(pr, "DUPLICATE: another contributor's file for %s was accepted first." % task)
                outcome = "duplicate"
            else:
                r = gh("pr", "merge", str(pr), "--repo", REPO, "--squash", "--match-head-commit", v["sha"],
                       "--subject", "accept %s by %s [arena-gh-1]" % (task, v["author"]), "--body", "checked at " + v["sha"])
                if r.returncode == 0:
                    merged += 1
                    outcome = "merged"
                elif accepted_on_main(task):
                    close(pr, "DUPLICATE: another contributor's file for %s was accepted first." % task)
                    outcome = "duplicate"
                else:
                    outcome = "not merged: %s" % (r.stderr.strip()[:120] or "the pull request changed")
        elif verdict == "REJECTED":
            close(pr, "REJECTED: %s%s\n%s\nFix the file and open a new pull request with one commit that adds only "
                      "that file." % (v["reason"], " (stage: %s)" % v["stage"] if v["stage"] else "", v["detail"]))
            outcome = "closed"
        elif verdict == "DUPLICATE":
            close(pr, "DUPLICATE: a file for %s is already accepted." % task)
            outcome = "closed"
        elif verdict == "FAULT":
            gh("label", "create", "maintenance", "--repo", REPO, "--force", "--color", "BFD4F2",
               "--description", "Skipped by the automatic check")
            gh("pr", "edit", str(pr), "--repo", REPO, "--add-label", "maintenance")
            gh("pr", "comment", str(pr), "--repo", REPO, "--body",
               "FAULT: the checker failed on this pull request. It is left open for the project starter.\n" + v["detail"])
            outcome = "flagged"
        else:
            outcome = "nothing to do"
        print(json.dumps({"pr": pr, "verdict": verdict, "outcome": outcome}), flush=True)
    if merged:
        n = gh("api", "repos/%s/contents/work?ref=main" % REPO, "--jq",
               '[.[] | select(.name | endswith(".js"))] | length').stdout.strip()
        if n.isdigit() and int(n) // every > (int(n) - merged) // every:
            gh("workflow", "run", "whole-project.yml", "--repo", REPO, "--ref", "main")
            print(json.dumps({"whole_project_check": "started", "accepted_files": int(n)}))
