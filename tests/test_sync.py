"""C3: repo matching, incremental planning, and the CLI against a fake tracker server."""
import json
import shutil
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from companion import antigravity, claude_code, cli, codex, storage, sync
from companion.repos import git_remotes, match_repo, normalise_remote

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
NOW = datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc)
REGISTERED = ["learningequality/kolibri"]
FORK = frozenset({"asha/kolibri"})


# --- Remotes -------------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "git@github.com:LearningEquality/kolibri.git",
    "https://github.com/learningequality/kolibri",
    "https://github.com/learningequality/kolibri.git",
    "https://token@github.com/learningequality/kolibri/",
    "ssh://git@github.com/learningequality/kolibri.git",
])
def test_github_remote_forms_normalise(url):
    assert normalise_remote(url) == "learningequality/kolibri"


@pytest.mark.parametrize("url", ["git@gitlab.com:a/b.git", "/local/path", "https://github.com/a"])
def test_non_github_remotes_are_ignored(url):
    assert normalise_remote(url) is None


def test_upstream_fork_and_unrelated():
    assert match_repo({"learningequality/kolibri"}, REGISTERED, "asha") == REGISTERED[0]
    assert match_repo(FORK, REGISTERED, "Asha") == REGISTERED[0]          # student's fork
    assert match_repo({"someone/kolibri"}, REGISTERED, "asha") is None    # not their fork
    assert match_repo({"asha/side-project"}, REGISTERED, "asha") is None


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def fork_checkout(tmp_path):
    repo = tmp_path / "kolibri"
    repo.mkdir()
    git("init", "-q", cwd=repo)
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "x",
        cwd=repo)
    git("remote", "add", "origin", "git@github.com:asha/kolibri.git", cwd=repo)
    git("remote", "add", "upstream", "https://github.com/learningequality/kolibri", cwd=repo)
    git_remotes.cache_clear()
    yield repo
    git_remotes.cache_clear()


def test_git_remotes_reads_all_remotes(fork_checkout):
    assert git_remotes(str(fork_checkout)) == {"asha/kolibri", "learningequality/kolibri"}


def test_git_remotes_in_a_worktree_and_subfolder(fork_checkout, tmp_path):
    worktree = tmp_path / "wt"
    git("worktree", "add", "-q", str(worktree), cwd=fork_checkout)
    (worktree / "src").mkdir()
    assert "asha/kolibri" in git_remotes(str(worktree / "src"))


def test_git_remotes_for_missing_or_plain_folders(tmp_path):
    git_remotes.cache_clear()
    assert git_remotes(str(tmp_path / "gone")) == frozenset()
    assert git_remotes(str(tmp_path)) == frozenset()


# --- Planning ---------------------------------------------------------------------------------

@pytest.fixture
def roots(tmp_path, monkeypatch):
    """Fixture logs copied somewhere writable; every fixture cwd looks like asha's fork,
    except the Claude legacy session, which pretends to be another project."""
    cc = shutil.copytree(FIXTURES / "claude_code" / "projects", tmp_path / "cc")
    cx = shutil.copytree(FIXTURES / "codex", tmp_path / "cx")
    ag = shutil.copytree(FIXTURES / "antigravity", tmp_path / "ag")

    def remotes(cwd):
        return FORK

    monkeypatch.setattr(sync, "git_remotes", remotes)
    return {claude_code: cc, codex: cx, antigravity: ag}


def run_plan(roots, state=None, registered=REGISTERED, now=NOW):
    return sync.plan(registered, "asha", state or {"files": {}}, roots=roots, now=now)


def all_intervals(result):
    return [i for p in result.payloads for i in p["intervals"]]


def test_plan_builds_strict_payloads(roots):
    result = run_plan(roots)
    assert {(p["source"], p["repo"]) for p in result.payloads} == {
        ("claude_code", "learningequality/kolibri"), ("codex", "learningequality/kolibri"),
        ("antigravity", "learningequality/kolibri")}
    for payload in result.payloads:
        assert set(payload) == {"client", "source", "repo", "intervals"}     # API.md §3
        assert payload["client"]["name"] == "companion"
        for interval in payload["intervals"]:
            assert set(interval) == {"start", "end", "kind", "ref"}
            assert interval["start"].endswith("Z") and len(interval["ref"]) == 64


def test_nothing_identifying_is_sent(roots):
    text = json.dumps(run_plan(roots).payloads)
    for secret in ("cc-main", "cx-desktop", "ag-main", "/home/asha", "redacted",
                   "Fix the failing", "kolibri/core"):
        assert secret not in text


def test_old_intervals_are_dropped(roots):
    result = run_plan(roots)
    starts = [i["start"] for i in all_intervals(result)]
    # cx-zst (22 Nov) is 10 days old: kept. Nothing older than 14 days is sent.
    assert min(starts) >= "2026-11-18"
    later = run_plan(roots, now=NOW + timedelta(days=8))
    assert later.too_old > 0
    assert all(i["start"] >= "2026-11-26" for i in all_intervals(later))


def test_unmatched_sessions_are_never_sent(roots, monkeypatch):
    monkeypatch.setattr(sync, "git_remotes", lambda cwd: frozenset({"asha/other"}))
    result = run_plan(roots)
    assert result.payloads == [] and result.unmatched > 0


def test_unchanged_files_are_skipped_next_time(roots):
    first = run_plan(roots)
    state = {"repos_key": sync.repos_key(REGISTERED, "asha"), "files": first.done_files}
    second = run_plan(roots, state)
    assert second.payloads == [] and second.unchanged == len(first.done_files)


def test_a_grown_session_is_resent_whole_with_the_same_start(roots):
    first = run_plan(roots)
    state = {"repos_key": sync.repos_key(REGISTERED, "asha"), "files": first.done_files}
    path = roots[claude_code] / "-home-asha-code-kolibri" / "cc-main.jsonl"
    extra = {"type": "user", "cwd": "/home/asha/code/kolibri", "timestamp": "2026-12-02T10:24:00Z",
             "origin": {"kind": "human"}, "message": {"content": "one more thing"}}
    with path.open("a") as f:
        f.write(json.dumps(extra) + "\n")
    second = run_plan(roots, state)
    blocks = [(i["start"], i["end"]) for i in all_intervals(second)]
    assert blocks == [("2026-12-02T10:00:00Z", "2026-12-02T10:05:00Z"),
                      ("2026-12-02T10:20:00Z", "2026-12-02T10:26:00Z")]   # same start, later end


def test_registering_another_repo_rescans_everything(roots):
    first = run_plan(roots)
    state = {"repos_key": sync.repos_key(REGISTERED, "asha"), "files": first.done_files}
    again = run_plan(roots, state, registered=REGISTERED + ["org/other"])
    assert again.unchanged == 0 and again.payloads


def test_large_uploads_are_split_at_500(roots, monkeypatch, tmp_path):
    many = tmp_path / "many" / "-p"
    many.mkdir(parents=True)
    lines = [json.dumps({"type": "user", "cwd": "/r", "origin": {"kind": "human"},
                         "timestamp": (NOW - timedelta(hours=1, minutes=10 * n)).strftime(
                             "%Y-%m-%dT%H:%M:%SZ"), "message": {"content": "x"}})
             for n in range(1100)]
    (many / "big.jsonl").write_text("\n".join(lines))
    result = run_plan({claude_code: many.parent, codex: tmp_path / "none"})
    assert result.too_old == 0
    assert [len(p["intervals"]) for p in result.payloads] == [500, 500, 100]


# --- CLI against a fake tracker -----------------------------------------------------------------

class FakeTracker(BaseHTTPRequestHandler):
    token = "good-token"
    posts: list = []
    fail_ingest = False

    def _send(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Authorization") != f"Token {self.token}":
            return self._send(401, {"detail": "no"})
        self._send(200, {"github_username": "asha", "repos": [
            {"full_name": "learningequality/kolibri", "hackatime_project": "kolibri"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeTracker.posts.append(body)
        if FakeTracker.fail_ingest:
            return self._send(503, {"detail": "down"})
        self._send(201, {"accepted": len(body["intervals"]), "updated": 0, "duplicates": 0})

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch, tmp_path, roots):
    FakeTracker.posts, FakeTracker.fail_ingest, FakeTracker.token = [], False, "good-token"
    httpd = HTTPServer(("127.0.0.1", 0), FakeTracker)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv("GSOC_TRACKER_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(claude_code, "default_root", lambda: roots[claude_code])
    monkeypatch.setattr(codex, "default_root", lambda: roots[codex])
    monkeypatch.setattr(antigravity, "default_root", lambda: roots[antigravity])
    monkeypatch.setattr(sync, "datetime", type("D", (datetime,), {"now": staticmethod(lambda tz=None: NOW)}))
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_login_checks_the_token(server, capsys):
    assert cli.main(["login", "--server", server, "wrong"]) == 1
    assert "wasn't accepted" in capsys.readouterr().err
    assert cli.main(["login", "--server", server, "good-token"]) == 0
    assert "learningequality/kolibri" in capsys.readouterr().out


def test_login_refuses_plain_http_to_remote_hosts(capsys):
    assert cli.main(["login", "--server", "http://tracker.example.org", "t"]) == 2


def test_dry_run_prints_payloads_and_sends_nothing(server, capsys):
    cli.main(["login", "--server", server, "good-token"])
    capsys.readouterr()
    assert cli.main(["sync", "--dry-run"]) == 0
    out = capsys.readouterr()
    assert FakeTracker.posts == []
    assert '"source": "codex"' in out.out and "dry run: nothing sent" in out.err
    blocks = [json.loads(chunk) for chunk in out.out.split("# Request")[1:]
              for chunk in [chunk.split("\n", 1)[1]]]
    assert all(b["repo"] == "learningequality/kolibri" for b in blocks)


def test_sync_uploads_then_skips_unchanged_files(server, capsys):
    cli.main(["login", "--server", server, "good-token"])
    assert cli.main(["sync"]) == 0
    sent = len(FakeTracker.posts)
    assert sent == 3                                      # one per source
    capsys.readouterr()
    assert cli.main(["sync"]) == 0
    assert len(FakeTracker.posts) == sent                 # nothing new to send
    out = capsys.readouterr().out
    # Not "0 session(s) in your GSoC repo": the guide says that means wrong remotes.
    assert "Nothing new since the last sync" in out
    assert "0 session(s) in your GSoC repo" not in out
    cli.main(["sync", "--dry-run", "--all"])               # --all shows everything again
    assert "# Request 1" in capsys.readouterr().out


def test_failed_upload_is_retried_next_run(server, capsys):
    cli.main(["login", "--server", server, "good-token"])
    FakeTracker.fail_ingest = True
    assert cli.main(["sync"]) == 1
    FakeTracker.fail_ingest = False
    FakeTracker.posts = []
    assert cli.main(["sync"]) == 0
    assert len(FakeTracker.posts) == 3                    # everything re-sent


def test_sync_with_a_revoked_token_says_so(server, capsys):
    cli.main(["login", "--server", server, "good-token"])
    FakeTracker.token = "regenerated-token"               # student pressed Regenerate
    capsys.readouterr()
    assert cli.main(["sync"]) == 1
    err = capsys.readouterr().err
    assert "wasn't accepted" in err and "gsoc-tracker login" in err
    assert "Couldn't reach" not in err                    # it did reach the tracker


def test_sync_when_the_tracker_is_down(server, capsys):
    cli.main(["login", "--server", server, "good-token"])
    config = storage.load_config()
    storage.save_config({**config, "server": "http://127.0.0.1:9"})   # nothing listens
    capsys.readouterr()
    assert cli.main(["sync"]) == 1
    err = capsys.readouterr().err
    assert "Couldn't reach the tracker at http://127.0.0.1:9" in err
    assert "next sync" in err


def test_config_file_is_private(server, tmp_path):
    import os
    import stat
    cli.main(["login", "--server", server, "good-token"])
    mode = stat.S_IMODE(os.stat(tmp_path / "home" / "config.json").st_mode)
    assert os.name == "nt" or mode == 0o600


def test_sync_without_login(server, capsys):
    assert cli.main(["sync"]) == 2
    assert "Not logged in" in capsys.readouterr().err


def test_skipped_compressed_files_point_to_the_fix():
    # pipx installs `zstandard` on Pythons before 3.14, so a skip means a broken install.
    result = sync.Plan(sessions=1, compressed_skipped=2)
    assert "pipx reinstall gsoc-tracker" in cli._summary(result, dry_run=False)


def test_no_agent_logs_at_all_says_where_it_looked():
    # Empty or missing ~/.codex and ~/.claude: not "nothing new since the last sync".
    text = cli._summary(sync.Plan(), dry_run=True)
    assert "No recent Codex, Claude Code or Antigravity sessions" in text
    assert "~/.codex" in text and "~/.gemini" in text


def test_package_and_client_versions_match():
    # pipx reads pyproject's version; payloads and User-Agent send __version__.
    # Bump both together, so the server can tell fixed clients from old ones.
    import re                                  # no tomllib: CI still runs Python 3.10
    from companion import __version__
    text = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text()
    assert re.search(r'^version = "([^"]+)"', text, re.M)[1] == __version__


def test_each_sync_starts_with_the_time(server, capsys):
    # sync.log collects a run every hour; without a time nobody can tell when it ran.
    import re
    stamp = re.compile(r"^--- \d{4}-\d{2}-\d{2} \d{2}:\d{2} [+-]\d{4} gsoc-tracker sync")
    cli.main(["login", "--server", server, "good-token"])
    capsys.readouterr()
    assert cli.main(["sync"]) == 0
    assert stamp.match(capsys.readouterr().out)
    # A failed run gets its time too: that's the run someone will go looking for.
    storage.save_config({**storage.load_config(), "server": "http://127.0.0.1:9"})
    assert cli.main(["sync"]) == 1
    assert stamp.match(capsys.readouterr().out)


def test_dry_run_output_is_only_the_requests(server, capsys):
    # The dry run's stdout is the exact JSON that would be sent: no time line there.
    cli.main(["login", "--server", server, "good-token"])
    capsys.readouterr()
    cli.main(["sync", "--dry-run"])
    assert capsys.readouterr().out.startswith("# Request 1")
