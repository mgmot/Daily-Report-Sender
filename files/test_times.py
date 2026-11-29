#!/usr/bin/python3
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import times

folder = Path(tempfile.mkdtemp())
at = lambda hm, day="2026-11-27": int(time.mktime(time.strptime(f"{day} {hm}", "%Y-%m-%d %H:%M")))
row = lambda repo, branch, *segs: {"repo": repo, "branch": branch, "start": segs[0][0], "end": segs[-1][1], "active": 0,
                                   "segments": [list(s) for s in segs]}
(folder / "a.json").write_text(json.dumps([row("dash", "main", (at("09:00"), at("10:00")))]))
(folder / "b.json").write_text(json.dumps([row("dash", "12-fix", (at("11:00"), at("11:30")))]))
(folder / "c.json").write_text(json.dumps([row("dash", "12-fix", (at("11:00"), at("11:30"))),
                                           row("api", "7-x", (at("11:00"), at("12:00")))]))
(folder / "d.json").write_text(json.dumps([row("api", "7-x", (at("15:00", "2026-11-26"), at("17:00", "2026-11-26")))]))
(folder / "e.json").write_text(json.dumps([row("api", "main", (at("16:00"), at("16:30")))]))
(folder / "old.json").write_text(json.dumps([{"repo": "api", "branch": "3-y", "start": at("13:00"), "end": at("14:00"), "active": 1800}]))
(folder / "bad.json").write_text("not json")

out = times.main(str(folder), at("17:00", "2026-11-26"), at("17:00"))
assert out["dash/12-fix"] == "11.27 09:00–11:30, Claude ~1.5h", out
assert out["api/7-x"] == "11.26 15:00 → 11.27 12:00, Claude ~1h today, ~3h total", out
assert out["api/main"] == "11.27 16:00–16:30, Claude ~0.5h", out
assert out["api/3-y"] == "11.27 13:00–13:30, Claude ~0.5h", out
assert "dash/main" not in out, "main work moved to the next branch made that day"
print("ok")
