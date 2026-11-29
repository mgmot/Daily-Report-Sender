#!/usr/bin/python3
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

DEFAULT_BRANCHES = {"main", "master", "develop", "dev"}
LOOKBACK = 60 * 86400


def load(folder, until):
    segs = []
    for f in Path(folder).glob("*.json"):
        try:
            rows = json.loads(f.read_text())
        except ValueError:
            continue
        for r in rows:
            for s, e in r.get("segments") or [[r["start"], r["start"] + r.get("active", 0)]]:
                if until - LOOKBACK <= s < until:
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
    live, total, today, prev = defaultdict(int), defaultdict(float), defaultdict(float), None
    for t, step, key in events:
        keys = [k for k, n in live.items() if n > 0]
        if keys and t > prev:
            for k in keys:
                total[k] += (t - prev) / len(keys)
                today[k] += max(0, t - max(prev, since)) / len(keys)
        live[key] += step
        prev = t
    return total, today


def half_hours(seconds):
    return int(seconds / 1800 + 0.5) / 2


def describe(start, end, total, today):
    d = lambda t: time.strftime("%m.%d", time.localtime(t))
    hm = lambda t: time.strftime("%H:%M", time.localtime(t))
    when = f"{d(start)} {hm(start)}" + (f"–{hm(end)}" if d(start) == d(end) else f" → {d(end)} {hm(end)}")
    t, a = half_hours(today), half_hours(total)
    if t:
        return f"{when}, Claude ~{t:g}h" + (f" today, ~{a:g}h total" if a != t else "")
    return f"{when}, Claude ~{a:g}h total" if a else when


def main(folder, since, until):
    segs = load(folder, until)
    reassign(segs)
    total, today = credit(segs, since)
    spans = {}
    for s, e, repo, branch in segs:
        span = spans.setdefault((repo, branch), [s, e])
        span[:] = [min(span[0], s), max(span[1], e)]
    return {f"{r}/{b}": describe(s, e, total[(r, b)], today[(r, b)]) for (r, b), (s, e) in spans.items()}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))))
