"""C2: Claude Code and Codex parsers against fixtures/ (see fixtures/expected.json)."""
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from companion import claude_code, codex
from companion.sessions import CompressedUnsupported, Session, parse_ts, zstd_supported

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text())
CC_ROOT = FIXTURES / "claude_code" / "projects"
CX_ROOT = FIXTURES / "codex"


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def parse_all(module, root):
    out = {}
    for path in module.session_files(root):
        try:
            session = module.parse(path)
        except CompressedUnsupported:
            continue
        if session:
            out[session.session_id] = session
    return out


# --- Claude Code -----------------------------------------------------------------------------

def test_claude_code_skips_subagent_files():
    names = [p.name for p in claude_code.session_files(CC_ROOT)]
    assert "agent-a1.jsonl" not in names
    assert "cc-main.jsonl" in names


@pytest.mark.parametrize("session_id", ["cc-main", "cc-legacy", "cc-fork"])
def test_claude_code_finds_only_typed_messages(session_id):
    session = parse_all(claude_code, CC_ROOT)[session_id]
    want = EXPECTED["claude_code"][session_id]
    assert session.cwd == want["cwd"]
    assert [iso(t) for t in session.human] == want["human"]


def test_claude_code_without_cwd_is_skipped():
    assert "cc-nocwd" not in parse_all(claude_code, CC_ROOT)


def test_pasted_text_starting_with_a_tag_is_still_human():
    record = {"type": "user", "origin": {"kind": "human"},
              "message": {"role": "user", "content": "<pasted_content id='x'>…"}}
    assert claude_code.is_human(record)


def test_tool_results_are_not_human_even_when_marked_external():
    record = {"type": "user", "userType": "external",
              "message": {"content": [{"type": "tool_result", "content": "x"}]}}
    assert not claude_code.is_human(record)


# --- Codex -------------------------------------------------------------------------------------

def test_codex_reads_sessions_archive_and_compressed():
    names = {p.name for p in codex.session_files(CX_ROOT)}
    assert any(n.endswith("cx-archived.jsonl") for n in names)
    assert any(n.endswith(".jsonl.zst") for n in names)


@pytest.mark.parametrize("session_id", ["cx-desktop", "cx-cli", "cx-archived"])
def test_codex_finds_only_typed_messages(session_id):
    session = parse_all(codex, CX_ROOT)[session_id]
    want = EXPECTED["codex"][session_id]
    assert session.cwd == want["cwd"]
    assert [iso(t) for t in session.human] == want["human"]


@pytest.mark.skipif(not zstd_supported(), reason="needs Python 3.14+ for .zst rollouts")
def test_codex_reads_compressed_rollouts():
    session = parse_all(codex, CX_ROOT)["cx-zst"]
    assert [iso(t) for t in session.human] == EXPECTED["codex"]["cx-zst"]["human"]


@pytest.mark.skipif(zstd_supported(), reason="only on Pythons without zstd")
def test_codex_compressed_raises_clearly_on_old_python():
    path = next(p for p in codex.session_files(CX_ROOT) if p.suffix == ".zst")
    with pytest.raises(CompressedUnsupported):
        codex.parse(path)


@pytest.mark.parametrize("session_id", ["cx-sub", "cx-guard", "cx-child"])
def test_codex_non_human_threads_are_skipped(session_id):
    assert session_id not in parse_all(codex, CX_ROOT)


def test_injected_role_user_items_are_not_human():
    record = {"type": "response_item", "payload": {"type": "message", "role": "user"}}
    assert not codex.is_human(record)


# --- Turning a session into what gets sent -----------------------------------------------------

def test_agent_heavy_session_yields_only_a_few_minutes():
    # cx-desktop: two typed messages, then 30+ minutes of agent tool calls.
    session = parse_all(codex, CX_ROOT)["cx-desktop"]
    total = sum((end - start for start, end in session.intervals()), timedelta())
    assert total == timedelta(minutes=4)          # 2 min tail after each message


def test_claude_code_blocks_use_the_shared_rule():
    session = parse_all(claude_code, CC_ROOT)["cc-main"]
    assert [(iso(s), iso(e)) for s, e in session.intervals()] == [
        ("2026-12-02T10:00:00.000Z", "2026-12-02T10:05:00.000Z"),
        ("2026-12-02T10:20:00.000Z", "2026-12-02T10:23:00.000Z")]


def test_ref_is_a_hash_of_source_and_session_id():
    session = Session(source="codex", session_id="abc", cwd="/x", path=Path("/x"))
    assert session.ref == hashlib.sha256(b"codex:abc").hexdigest()
    assert "abc" not in session.ref


def test_long_sessions_are_cut_to_sixty_minutes():
    start = parse_ts("2026-12-02T10:00:00Z")
    session = Session(source="codex", session_id="s", cwd="/x", path=Path("/x"),
                      human=[start + timedelta(minutes=4 * n) for n in range(30)])
    assert all(end - begin <= timedelta(minutes=60) for begin, end in session.intervals())


@pytest.mark.parametrize("raw", [None, "", "yesterday", "2026-12-02T10:00:00", 12])
def test_bad_timestamps_are_ignored(raw):
    assert parse_ts(raw) is None


def test_truncated_lines_do_not_break_a_file(tmp_path):
    path = tmp_path / "s.jsonl"
    good = {"type": "user", "cwd": "/r", "timestamp": "2026-12-02T10:00:00Z",
            "message": {"content": "hi"}}
    path.write_text(json.dumps(good) + "\n" + '{"type": "user", "timest' + "\n[1,2]\n")
    session = claude_code.parse(path)
    assert [iso(t) for t in session.human] == ["2026-12-02T10:00:00.000Z"]


def test_missing_roots_yield_nothing(tmp_path):
    assert list(claude_code.session_files(tmp_path / "nope")) == []
    assert list(codex.session_files(tmp_path / "nope")) == []
