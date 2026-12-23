"""For the GitHub Action (.github/actions/iaw): one sticky pull request comment updated in place, and the gate that
fails a check on new failures only (or on any). Standard library only.

python -m iaw.ci comment --report REPORT.md --repo OWNER/NAME --pr N      (GITHUB_TOKEN from the environment)
python -m iaw.ci gate --results DIR [--base FILE] --fail-on new|any|never
"""
import argparse
import json
import os
import sys
import urllib.request

from iaw.report_v2 import load_rows, setup_of

MARKER = "<!-- is-ai-working report -->"
API = "https://api.github.com"


def request(method, url, token, data=None):
    """One GitHub REST call; returns the parsed JSON body."""
    req = urllib.request.Request(url, method=method, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "is-ai-working"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read() or b"null")


def upsert_comment(repo, pr, body, token, http=request, api=API):
    """Keep one comment with MARKER on the pull request: create it, update it in place, or leave it when unchanged."""
    body = f"{MARKER}\n{body}"
    page, mine = 1, None
    while mine is None:
        batch = http("GET", f"{api}/repos/{repo}/issues/{pr}/comments?per_page=100&page={page}", token) or []
        mine = next((c for c in batch if MARKER in (c.get("body") or "")), None)
        if len(batch) < 100:
            break
        page += 1
    if mine and mine["body"] == body:
        return "unchanged"
    if mine:
        http("PATCH", f"{api}/repos/{repo}/issues/comments/{mine['id']}", token, {"body": body})
        return "updated"
    http("POST", f"{api}/repos/{repo}/issues/{pr}/comments", token, {"body": body})
    return "created"


def statuses(rows):
    """{(setup, system, code): status}, newest baseline row per test (fix runs left out)."""
    out = {}
    for r in sorted(rows, key=lambda r: r["provenance"].get("date", "")):
        if not r["agent"].get("rules"):
            out[(setup_of(r), r["system"]["name"], r["test"]["code"])] = r["outcome"]["status"]
    return out


def gate(rows, base_rows, fail_on="new"):
    """The tests that fail the check: "any" = every failing test; "new" = failing now and passing on the base."""
    now, base = statuses(rows), statuses(base_rows or [])
    failing = sorted(k for k, s in now.items() if s == "FAIL")
    if fail_on == "never":
        return []
    if fail_on == "any":
        return failing
    return [k for k in failing if base.get(k) == "PASS"]


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m iaw.ci")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("comment")
    c.add_argument("--report", required=True, help="report.md to post")
    c.add_argument("--repo", required=True)
    c.add_argument("--pr", required=True)
    g = sub.add_parser("gate")
    g.add_argument("--results", required=True)
    g.add_argument("--base", help="the base branch's saved results.jsonl (missing = nothing passed before)")
    g.add_argument("--fail-on", default="new", choices=["new", "any", "never"])
    a = p.parse_args(argv)
    if a.cmd == "comment":
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            print("no GITHUB_TOKEN: comment skipped")
            return 0
        body = open(a.report, encoding="utf-8").read()
        print("comment", upsert_comment(a.repo, a.pr, body, token))
        return 0
    base = load_rows(a.base) if a.base and os.path.exists(a.base) and os.path.getsize(a.base) else []
    bad = gate(load_rows(a.results), base, a.fail_on)
    for setup, system, code in bad:
        print(f"FAIL {code} on {setup} x {system}" + (" (passed on the base branch)" if a.fail_on == "new" else ""))
    print(f"gate ({a.fail_on}): {'failed' if bad else 'passed'}")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
