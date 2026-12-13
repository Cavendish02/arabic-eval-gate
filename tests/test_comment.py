import json
from evalgate import comment

def test_fork_pr_is_skipped(tmp_path, monkeypatch):
    ev = tmp_path / "e.json"
    ev.write_text(json.dumps({"pull_request": {"number": 3, "head": {"repo": {"full_name": "someone/fork"}}}}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(ev))
    monkeypatch.setenv("GITHUB_REPOSITORY", "me/repo")
    assert comment.pr_number() is None

def test_upsert_edits_existing(tmp_path, monkeypatch):
    ev = tmp_path / "e.json"
    ev.write_text(json.dumps({"pull_request": {"number": 3, "head": {"repo": {"full_name": "me/repo"}}}}))
    for k, v in {"GITHUB_EVENT_PATH": str(ev), "GITHUB_REPOSITORY": "me/repo", "GITHUB_TOKEN": "t"}.items():
        monkeypatch.setenv(k, v)
    calls = []
    def fake(method, url, token, body=None):
        calls.append((method, url))
        return [{"id": 9, "body": comment.MARKER + " old"}] if method == "GET" else {}
    monkeypatch.setattr(comment, "_api", fake)
    comment.upsert_comment("new")
    assert calls[-1] == ("PATCH", "https://api.github.com/repos/me/repo/issues/comments/9")

def test_api_error_never_raises(tmp_path, monkeypatch):
    ev = tmp_path / "e.json"
    ev.write_text(json.dumps({"pull_request": {"number": 3, "head": {"repo": {"full_name": "me/repo"}}}}))
    for k, v in {"GITHUB_EVENT_PATH": str(ev), "GITHUB_REPOSITORY": "me/repo", "GITHUB_TOKEN": "t"}.items():
        monkeypatch.setenv(k, v)
    def boom(*a, **k):
        raise OSError("403")
    monkeypatch.setattr(comment, "_api", boom)
    comment.upsert_comment("x")
