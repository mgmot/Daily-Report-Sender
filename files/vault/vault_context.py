#!/usr/bin/python3
import json
import re
import subprocess
import sys
import traceback
from datetime import datetime

from vault_digest import HOME, LINE_CHARS, VAULT, project_name, project_root, save_compaction, session_dir, short, write_note

BUILDER = HOME / ".claude/graphify-to-vault.py"
MAX_START_CHARS = 3000


def recent_timeline(folder, skip_session=""):
    days = {}
    for note in sorted(folder.glob("*.md"), reverse=True)[:40]:
        if skip_session and skip_session[:8] in note.name:
            continue
        match = re.search(r"## Timeline\n((?:- .*\n?)+)", note.read_text(encoding="utf-8", errors="ignore"))
        if match:
            days.setdefault(note.name[:10], []).extend(match.group(1).splitlines())
    used, picked = 0, []
    for day in sorted(days, reverse=True):
        kept = []
        for line in sorted(days[day], reverse=True):
            used += len(line[:LINE_CHARS]) + 1
            if used > MAX_START_CHARS:
                break
            kept.append(line[2:LINE_CHARS])
        if kept:
            picked.append((day, kept[::-1]))
        if used > MAX_START_CHARS:
            break
    return picked[::-1]


def start_context(payload):
    folder = session_dir(payload.get("cwd", ""))
    days = recent_timeline(folder, payload.get("session_id", ""))
    if not days:
        return ""
    out = [f"# Previous work in {folder.name} (Obsidian vault)"]
    for day, lines in days:
        out += [day, *[f"  {line}" for line in lines]]
    out.append(f'Older sessions and details: grep -ril "<term>" "{folder}"')
    return "\n".join(out)


def refresh_graph(cwd):
    root = project_root(cwd)
    marker = VAULT / "Graphs" / project_name(root) / ".commit"
    if not marker.exists():
        return
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head and head != marker.read_text().strip():
        subprocess.Popen([str(BUILDER), str(root)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def main():
    payload = json.load(sys.stdin)
    event = payload.get("hook_event_name")
    if event == "SessionStart":
        refresh_graph(payload.get("cwd", ""))
        if payload.get("source") in ("startup", "clear"):
            print(start_context(payload))
    elif event == "PostCompact":
        save_compaction(payload)
    else:
        write_note(payload)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with open(HOME / ".claude/vault-context.log", "a") as log:
            log.write(f"{datetime.now()}\n{traceback.format_exc()}\n")
