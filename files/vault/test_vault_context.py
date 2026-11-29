#!/usr/bin/python3
import json
import os
import sys
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ["VAULT_CLAUDE_DIR"] = str(tmp / "vault")
os.environ["REPORT_SESSIONS_DIR"] = str(tmp / "sessions")
sys.path.insert(0, str(Path(__file__).parent))
import vault_context as vc
import vault_digest as vd


def entry(kind, content, stamp="2026-11-02T01:00:00.000Z", **extra):
    message = {"content": content}
    if kind == "assistant":
        message["usage"] = {"input_tokens": 1}
    return json.dumps({"type": kind, "timestamp": stamp, "message": message, **extra})


cwd = tmp / "my-repo-"
cwd.mkdir()
transcript = tmp / "t.jsonl"
transcript.write_text("\n".join([
    "not json",
    json.dumps({"type": "custom-title", "customTitle": "Fix deposit"}),
    entry("user", "<command-name>/clear</command-name>"),
    entry("user", "<system-reminder>secret rules</system-reminder>fix deposit token=abcd1234efgh please",
          gitBranch="12-deposit"),
    entry("assistant", [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/a/deposit.tsx"}},
                        {"type": "tool_use", "name": "Bash", "input": {"command": "git push origin x"}}]),
    entry("user", [{"type": "tool_result", "content": "done"}]),
    entry("assistant", [{"type": "text", "text": "Deposit modal fixed. More detail follows here."}],
          stamp="2026-11-02T03:30:00.000Z", gitBranch="12-deposit"),
    entry("assistant", [{"type": "text", "text": "sidechain noise"}], isSidechain=True),
]))
payload = {"cwd": str(cwd), "session_id": "abcdef1234567890", "transcript_path": str(transcript),
           "hook_event_name": "Stop"}

note = vd.write_note(payload)
body = note.read_text()
assert note.parent.name == "my-repo", note
assert note.name.endswith("-abcdef12.md")
assert "Deposit modal fixed." in body and "More detail" in body
assert "(deposit.tsx)" in body and "/a/deposit.tsx" in body and "git push origin x" in body
assert "abcd1234efgh" not in body and "[redacted]" in body
assert "secret rules" not in body and "sidechain noise" not in body and "/clear" not in body
assert 'title: "Fix deposit"' in body
assert 'branches: ["12-deposit"]' in body and "- 12-deposit: 2026-11-02" in body
rows = json.loads((tmp / "sessions" / "abcdef1234567890.json").read_text())
assert rows == [{"repo": "my-repo", "branch": "12-deposit", "start": 1793581200, "end": 1793590200, "active": 0,
                 "segments": [[1793581200, 1793581200], [1793590200, 1793590200]]}], rows

assert "Deposit modal fixed." not in vc.start_context(payload), "own session must be skipped"
later = {**payload, "session_id": "zzzzzzzz"}
context = vc.start_context(later)
assert "Previous work in my-repo" in context and "Deposit modal fixed." in context
assert "More detail" not in context

compact = vd.save_compaction({**payload, "compact_summary": "Long summary password=hunter2hunter2"})
assert "Long summary" in compact.read_text() and "hunter2" not in compact.read_text()
assert "Context compacted" in vc.start_context(later)
assert vd.save_compaction({**payload}) is None

one_call = tmp / "one.jsonl"
one_call.write_text("\n".join([entry("user", "hi"), entry("assistant", [{"type": "text", "text": "hello"}])]))
assert vd.write_note({**payload, "transcript_path": str(one_call)}) is None
assert vd.write_note({**payload, "transcript_path": str(tmp / "missing.jsonl")}) is None
assert vd.write_note({**payload, "cwd": str(tmp / ".claude-mem" / "x")}) is None

folder = vd.session_dir(str(cwd))
many = "\n".join(f"- {h:02d}:{m:02d} entry {'x' * 120}" for h in range(10, 20) for m in range(60))
(folder / "2026-11-03-big.md").write_text(f"## Timeline\n{many}\n\n## Other\n- ignored\n")
capped = vc.start_context(later)
assert len(capped) < vc.MAX_START_CHARS + 400, len(capped)
assert "19:59" in capped and "ignored" not in capped and "2026-11-03" in capped

busy = tmp / "busy.jsonl"
busy.write_text("\n".join(entry(k, c, stamp=f"2026-11-02T{t}:00.000Z", gitBranch="7-x") for k, c, t in [
    ("user", "start", "01:00"), ("assistant", [{"type": "text", "text": "a"}], "01:10"),
    ("user", "after lunch", "02:30"), ("assistant", [{"type": "text", "text": "b"}], "02:35")]))
assert vd.parse_transcript(busy)[3]["7-x"][2] == 900, "the 80 min lunch gap is idle, 10 + 5 min count"

switch = tmp / "switch.jsonl"
switch.write_text("\n".join(entry(k, c, stamp=f"2026-11-02T{t}:00.000Z", gitBranch=b) for k, c, t, b in [
    ("user", "go", "01:00", "main"), ("assistant", [{"type": "text", "text": "a"}], "01:05", "main"),
    ("assistant", [{"type": "text", "text": "b"}], "01:04", "main"), ("user", "branch", "01:10", "9-fix")]))
spans = vd.parse_transcript(switch)[3]
assert spans["main"][2] == 300 and spans["9-fix"][2] == 300, "out-of-order line ignored, switch gap goes to the new branch"

assert vd.project_name(vd.HOME) == "home" and vd.project_name(vd.HOME / "Documents") == "documents"
assert vd.short("a sk-abcdefghijklmnopqrstuv b") == "a [redacted] b"
print("ok")
