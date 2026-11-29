import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

HOME = Path.home()
VAULT = Path(os.environ.get("VAULT_CLAUDE_DIR", HOME / "Documents/Obsidian Vault/Claude"))
IDLE_SECONDS = 900
REPORT_SESSIONS = Path(os.environ.get("REPORT_SESSIONS_DIR", HOME / ".config/daily-report/sessions"))
LINE_CHARS = 150
SECRET = re.compile(
    r"sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+"
    r"|(?i:bearer\s+)[A-Za-z0-9._-]{16,}"
    r"|(?i:(?:api[_-]?key|token|secret|password)\s*[=:]\s*)[^\s\"'&]{8,}"
)
WRAPPERS = re.compile(r"<(system-reminder|pasted_content)[^>]*>.*?</\1[^>]*>", re.S)
NOT_A_PROMPT = ("<command-", "<local-command", "<ide_", "<ci-monitor", "<side-sessions",
                "<task-notification", "Caveat:", "Base directory for this skill")
KEY_COMMAND = re.compile(r"\b(git (commit|push|rebase)|gh pr (create|merge)"
                         r"|(pnpm|bun|npm)( run)? (test|build|e2e)|playwright test)\b")


def redact(text):
    return SECRET.sub("[redacted]", text)


def short(text, limit=LINE_CHARS):
    flat = " ".join(redact(text).replace("*", "").replace("`", "").split())
    first = re.split(r"(?<=[.!?:])\s", flat, maxsplit=1)[0]
    return first if len(first) <= limit else first[:limit - 1] + "…"


def project_root(cwd):
    done = subprocess.run(["git", "-C", cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                          capture_output=True, text=True)
    return Path(done.stdout.strip()).parent if done.returncode == 0 else Path(cwd)


def project_name(root):
    if root == HOME:
        return "home"
    return "documents" if root == HOME / "Documents" else root.name.rstrip("-")


def local_time(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def parse_transcript(path):
    turns, calls, title, segments, last = [], 0, "", [], None
    for raw in open(path, errors="ignore"):
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        title = entry.get("customTitle") or title
        if entry.get("isSidechain") or entry.get("isMeta"):
            continue
        branch, stamp = entry.get("gitBranch"), entry.get("timestamp")
        if branch and branch != "HEAD" and stamp:
            when = max(local_time(stamp), last) if last else local_time(stamp)
            near = last is not None and (when - last).total_seconds() <= IDLE_SECONDS
            if near and segments[-1][0] == branch:
                segments[-1][2] = when
            else:
                segments.append([branch, last if near else when, when])
            last = when
        message = entry.get("message") or {}
        content = message.get("content")
        if entry.get("type") == "user" and content:
            prompt = WRAPPERS.sub("", text_of(content)).strip()
            if prompt and not prompt.startswith(NOT_A_PROMPT):
                turns.append({"time": local_time(entry["timestamp"]), "prompt": prompt, "reply": "",
                              "files": [], "commands": []})
        elif entry.get("type") == "assistant" and message.get("usage"):
            calls += 1
            for block in content if isinstance(content, list) and turns else []:
                if block.get("type") == "text" and block.get("text", "").strip():
                    turns[-1]["reply"] = block["text"]
                elif block.get("type") == "tool_use":
                    data = block.get("input") or {}
                    if block.get("name") in ("Edit", "Write", "NotebookEdit") and data.get("file_path"):
                        turns[-1]["files"].append(data["file_path"])
                    elif block.get("name") == "Bash" and KEY_COMMAND.search(data.get("command", "")):
                        turns[-1]["commands"].append(short(data["command"], 100))
    return turns, calls, title, branch_spans(segments)


def branch_spans(segments):
    spans = {}
    for branch, start, end in segments:
        span = spans.setdefault(branch, [start, end, 0, []])
        span[:3] = [min(span[0], start), max(span[1], end), span[2] + (end - start).total_seconds()]
        span[3].append([int(start.timestamp()), int(end.timestamp())])
    return spans


def save_spans(sid, project, spans):
    if not spans or not REPORT_SESSIONS.parent.is_dir():
        return
    REPORT_SESSIONS.mkdir(exist_ok=True)
    rows = [{"repo": project, "branch": b, "start": int(s.timestamp()), "end": int(e.timestamp()), "active": int(a),
             "segments": segs} for b, (s, e, a, segs) in spans.items()]
    (REPORT_SESSIONS / f"{sid}.json").write_text(json.dumps(rows))


def session_dir(cwd):
    folder = VAULT / "Sessions" / project_name(project_root(cwd))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_note(payload):
    cwd, transcript = payload.get("cwd", ""), payload.get("transcript_path", "")
    if not transcript or not Path(transcript).exists() or ".claude-mem" in cwd:
        return None
    turns, calls, title, spans = parse_transcript(transcript)
    if not turns or calls < 2:
        return None
    timeline, asked, changed, commands = [], [], [], []
    for turn in turns:
        names = list(dict.fromkeys(Path(f).name for f in turn["files"]))[:3]
        suffix = f" ({', '.join(names)})" if names else ""
        timeline.append(f"- {turn['time']:%H:%M} {short(turn['reply'] or turn['prompt'])}{suffix}")
        asked.append(f"- {turn['time']:%H:%M} {short(turn['prompt'], 300)}")
        changed += turn["files"]
        commands += turn["commands"]
    sid = payload.get("session_id", "unknown")
    lines = ["---", f"project: {session_dir(cwd).name}", f"session: {sid}", f"cwd: {json.dumps(cwd)}",
             f"title: {json.dumps(title)}", f"branches: {json.dumps(list(spans))}",
             f"updated: {datetime.now():%Y-%m-%d %H:%M}", "---", "",
             "## Timeline", *timeline, "", "## Asked", *asked[-40:], "",
             "## Branches", *[f"- {b}: {s:%Y-%m-%d %H:%M} → {e:%Y-%m-%d %H:%M}, {a / 3600:.1f}h active" for b, (s, e, a, _) in spans.items()], "",
             "## Files changed", *[f"- {f}" for f in dict.fromkeys(changed)], "",
             "## Key commands", *[f"- {c}" for c in dict.fromkeys(commands)], "",
             "## Last reply", redact(turns[-1]["reply"])[:2000], ""]
    save_spans(sid, session_dir(cwd).name, spans)
    note = session_dir(cwd) / f"{turns[0]['time']:%Y-%m-%d}-{sid[:8]}.md"
    note.write_text("\n".join(lines), encoding="utf-8")
    return note


def save_compaction(payload):
    summary = payload.get("compact_summary") or payload.get("summary")
    if not summary:
        return None
    now = datetime.now()
    note = session_dir(payload.get("cwd", "")) / f"{now:%Y-%m-%d}-{payload.get('session_id', 'unknown')[:8]}-compact-{now:%H%M%S}.md"
    body = f"## Timeline\n- {now:%H:%M} Context compacted; summary saved in {note.name}\n\n## Summary\n{redact(summary)}\n"
    note.write_text(body, encoding="utf-8")
    return note
