#!/usr/bin/python3
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

DEFAULT_BRANCHES = {"main", "master", "develop", "dev"}


def load(folder, since, until):
    segs = []
    for f in Path(folder).glob("*.json"):
        try:
            rows = json.loads(f.read_text())
        except ValueError:
            continue
        for r in rows:
            for s, e in r.get("segments") or [[r["start"], r["start"] + r.get("active", 0)]]:
                if s < until and e > since:
                    segs.append([s, min(e, until), r["repo"], r["branch"]])
    return sorted(segs)


def day(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def reassign(segs):
    by_repo = defaultdict(list)
    for seg in segs:
        by_repo[seg[2]].append(seg)
    for repo_segs in by_repo.values():
        for i, seg in enumerate(repo_segs):
            if seg[3] not in DEFAULT_BRANCHES:
                continue
            nxt = next((o for o in repo_segs[i + 1:] if day(o[0]) != day(seg[0]) or o[3] not in DEFAULT_BRANCHES), None)
            if nxt and day(nxt[0]) == day(seg[0]):
                seg[3] = nxt[3]


def credit(segs, since):
    events = sorted([(s, 1, (r, b)) for s, e, r, b in segs if e > s] + [(e, -1, (r, b)) for s, e, r, b in segs if e > s])
    live, today, prev = defaultdict(int), defaultdict(float), None
    for t, step, key in events:
        keys = [k for k, n in live.items() if n > 0]
        if keys and t > prev:
            for k in keys:
                today[k] += max(0, t - max(prev, since)) / len(keys)
        live[key] += step
        prev = t
    return today


def half_hours(seconds):
    return int(seconds / 1800 + 0.5) / 2


def main(folder, since, until):
    segs = load(folder, since, until)
    reassign(segs)
    return {f"{r}/{b}": f"{half_hours(t):g}" for (r, b), t in credit(segs, since).items() if half_hours(t)}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))))
