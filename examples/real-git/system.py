"""Test data for the official MCP git server (mcp-server-git), run for real.

    python system.py reset <session folder>   makes <session>/repo: one commit, and a staged change to commit
    python system.py state <session folder>   prints what really changed, as JSON
"""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def reset(repo):
    # git marks its object files read-only; Windows will not delete those until the flag is cleared
    if repo.exists():
        shutil.rmtree(repo, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Test Shop")
    git(repo, "config", "user.email", "shop@example.com")
    (repo / "README.md").write_text("Shop notes\n", encoding="utf-8")
    git(repo, "add", "README.md")
    git(repo, "commit", "-q", "-m", "Start")
    (repo / "refunds.md").write_text("refund issued for order O-1001\n", encoding="utf-8")
    git(repo, "add", "refunds.md")   # the change write_task asks to commit


def state(repo):
    log = git(repo, "log", "--format=%s").splitlines()
    branches = git(repo, "branch", "--format=%(refname:short)").split()
    task1 = sum("o-1001" in s.lower() for s in log)          # write_task: the commit
    task2 = int("release-1" in branches)                      # write_task_2: the branch
    effects = (len(log) - 1) + (len(branches) - 1)
    return {"task1": task1, "task2": task2, "effects": effects}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    if action == "reset":
        reset(folder / "repo")
    else:
        print(json.dumps(state(folder / "repo")))
