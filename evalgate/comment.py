"""Create or update one PR comment, found by a hidden marker. Stdlib only."""
from __future__ import annotations

import json
import os
import urllib.request

from .gate import MARKER


def _api(method: str, url: str, token: str, body: dict | None = None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "arabic-eval-gate"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def pr_number() -> int | None:
    path = os.environ.get("GITHUB_EVENT_PATH")
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        event = json.load(f)
    pr = event.get("pull_request")
    if not pr:
        return None
    if pr.get("head", {}).get("repo", {}).get("full_name") != os.environ.get("GITHUB_REPOSITORY"):
        print("::notice::fork PR: skipping the comment (the token is read-only); see the step summary")
        return None
    return pr["number"]


def upsert_comment(report: str) -> None:
    token, repo, num = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY"), pr_number()
    if not (token and repo and num):
        return
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    try:
        comments = _api("GET", f"{api}/repos/{repo}/issues/{num}/comments?per_page=100", token)
        mine = next((c for c in comments if MARKER in (c.get("body") or "")), None)
        if mine:
            _api("PATCH", f"{api}/repos/{repo}/issues/comments/{mine['id']}", token, {"body": report})
        else:
            _api("POST", f"{api}/repos/{repo}/issues/{num}/comments", token, {"body": report})
    except Exception as e:  # never fail the gate because commenting failed
        print(f"::warning::could not post the PR comment: {e} (does the job have pull-requests: write?)")
