#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
dir="$(cd "$(dirname "$0")" && pwd)"
mode=${1:-send}
trap 's=$?; [ $s = 0 ] || osascript -e "display notification \"$mode failed (exit $s), see the logs in $dir\" with title \"Daily report\"" >/dev/null 2>&1 || true' EXIT
today=${REPORT_DATE:-$(date +%Y-%m-%d)}
prev=$today
while prev=$(date -j -v-1d -f %Y-%m-%d "$prev" +%Y-%m-%d); [ "$(date -j -f %Y-%m-%d "$prev" +%u)" -gt 5 ]; do :; done
me=$(gh api user --jq .login)
name=$(cat "$dir/name" 2>/dev/null || true)
header="$(date -j -f %Y-%m-%d "$today" +%m.%d) Report${name:+ ($name)}:"
since=$(date -j -f "%Y-%m-%d %H:%M:%S" "$prev 17:00:00" +%s)
until=$(date -j -f "%Y-%m-%d %H:%M:%S" "$today 17:00:00" +%s)
mkdir -p "$dir/state"
find "$dir/state" -type f -mtime +7 -delete
draft="$dir/state/draft-$today.txt"
edited="$dir/state/edited-$today"
sent="$dir/state/sent-$today"
skipped="$dir/state/skipped-$today"

prs() {
  { for who in author assignee; do gh api -X GET search/issues \
    -f q="$who:$me type:pr updated:>=${prev}T17:00:00+08:00" -f per_page=100 \
    --jq ".items[]
      | (.pull_request.merged_at // null | if . then fromdateiso8601 else null end) as \$m
      | select((.created_at | fromdateiso8601) < $until)
      | select(.state == \"open\" or (\$m != null and \$m >= $since))
      | {repo: (.repository_url | sub(\".*/\"; \"\")), url: .html_url, title: (.title | rtrimstr(\" \")), body: ((.body // \"\")[:400]),
         status: (if \$m != null and \$m < $until then \"done\" elif .draft then \"in progress\" else \"in review\" end)}" || exit 1; done |
    jq -s 'unique_by(.url)' | worked && branches; } |
    jq -s --slurpfile names "$dir/projects.json" 'map(.project = ($names[0][.repo] // .repo))
      | sort_by(.project, {"done": 0, "in review": 1, "in progress": 2}[.status])'
}

branches() {
  gh api graphql -f q="is:issue is:open involves:$me" -f since="${prev}T17:00:00+08:00" -f query='
    query($q: String!, $since: GitTimestamp!) { search(type: ISSUE, query: $q, first: 100) { nodes { ... on Issue {
      url title body repository { name }
      linkedBranches(first: 5) { nodes { ref {
        associatedPullRequests(states: [OPEN, MERGED]) { totalCount }
        target { ... on Commit { history(since: $since, first: 50) { nodes {
          committedDate messageHeadline author { user { login } } committer { user { login } } } } } } } } } } } } }' \
    --jq ".data.search.nodes[] | . as \$i | .linkedBranches.nodes[]?.ref
      | select(. != null and .associatedPullRequests.totalCount == 0)
      | [.target.history.nodes[]
        | select(.author.user.login == \"$me\" or .committer.user.login == \"$me\")
        | select((.committedDate | fromdateiso8601) as \$d | \$d >= $since and \$d < $until)
        | .messageHeadline | select(startswith(\"Merge \") | not)] as \$c
      | select(\$c | length > 0)
      | {repo: \$i.repository.name, url: \$i.url, title: \$i.title, body: ((\$i.body // \"\")[:400]), status: \"in progress\", commits: \$c}"
}

worked() {
  local pr api msgs
  jq -c '.[]' | while read -r pr; do
    api=$(jq -r '.url | sub("https://github.com/"; "repos/") | sub("/pull/"; "/pulls/")' <<<"$pr")/commits
    msgs=$(gh api --paginate "$api" --jq "[.[]
      | select(.author.login == \"$me\" or .committer.login == \"$me\")
      | select((.commit.committer.date | fromdateiso8601) as \$d | \$d >= $since and \$d < $until)
      | .commit.message | split(\"\n\")[0] | select(startswith(\"Merge \") | not)]" | jq -s add) || exit 1
    jq -c --argjson c "$msgs" '.commits = $c | select(.status == "done" or ($c | length) > 0)' <<<"$pr"
  done
}

polish() {
  local key
  key=$(tr -d '[:space:]' < "$dir/groq_key" 2>/dev/null) || return 1
  [ -n "$key" ] || return 1
  jq -n --arg prs "$1" --arg prev "$(cat "$dir/state/draft-$prev.txt" 2>/dev/null)" '{model: "openai/gpt-oss-120b",messages: [{role: "user", content: ("You write a software developer'"'"'s daily work report for their manager. "
    + "For each pull request below write exactly one line: \"- <clear, specific summary of the work, at most 15 words> (<status>)\". "
    + "The \"commits\" field of each item lists the commit messages of the work done on it today: describe what those commits did, "
    + "using the title and body only for context; if commits is empty, summarize from the title and body. Do not mention the project or repo name. "
    + "Keep the status word exactly as given, keep the same order, "
    + "no intro, no extra text, no markdown besides the leading dash. "
    + "The previous report is below. Never repeat one of its lines word for word: describe what is new in this one, "
    + "and if nothing new is clear, start the summary with \"Continued:\".\n\nPrevious report:\n" + $prev
    + "\n\nPull requests (JSON):\n" + $prs)}]}' |
    curl -fsS --max-time 30 -H "Authorization: Bearer $key" -H 'Content-Type: application/json' -d @- \
      "https://api.groq.com/openai/v1/chat/completions" |
    jq -er '.choices[0].message.content | split("\n") | map(sub("\\s+$"; "") | select(startswith("- "))) | if length > 0 then join("\n") else error end'
}

build() {
  local json lines
  json=$(prs) || { echo "$today: GitHub lookup failed" >&2; exit 1; }
  if [ "$json" = "[]" ]; then
    echo '[]' > "$draft.json" && printf '%s\n\n' "$header" > "$draft" && rm -f "$edited" "$draft.open"
    return 1
  fi
  printf '%s\n' "$json" > "$draft.json"
  lines=$(polish "$json") && [ "$(wc -l <<<"$lines")" -eq "$(jq length <<<"$json")" ] ||
    lines=$(jq -r '.[] | "- \(.title) (\(.status))"' <<<"$json")
  lines=$(jq -rn --argjson prs "$json" --arg lines "$lines" '[($lines | split("\n")), $prs] | transpose
    | group_by(.[1].project) | map("*\(.[0][1].project)*\n" + (map(.[0]) | join("\n"))) | join("\n\n")')
  printf '%s\n\n%s\n' "$header" "$lines" > "$draft"
  rm -f "$edited"
  jq -e 'any(.status != "done")' <<<"$json" >/dev/null && touch "$draft.open" || rm -f "$draft.open"
}

case "$mode" in
  --dry-run)
    draft=$(mktemp) && edited="$draft.edited"
    build || { echo "$today: no PRs"; exit 0; }
    cat "$draft"
    rm -f "$draft" "$draft.open" "$draft.json" ;;
  draft)
    build || echo "$today: no PRs" ;;
  review)
    [ -e "$sent" ] || [ -e "$skipped" ] && exit 0
    [ -e "$edited" ] || build || echo "$today: no PRs, opening an empty draft"
    [ -e "$draft.open" ] || sleep 600
    [ -e "$sent" ] || [ -e "$skipped" ] && exit 0
    /usr/bin/python3 "$dir/review.py" "$today" ;;
  send)
    [ -e "$sent" ] && { echo "$today: already sent"; exit 0; }
    [ -e "$skipped" ] && { echo "$today: skipped"; exit 0; }
    [ -e "$edited" ] || build || { echo "$today: no PRs, nothing sent"; exit 0; }
    jq -n --rawfile text "$draft" '{text: ($text | rtrimstr("\n"))}' |
      curl -fsS -X POST -H 'Content-Type: application/json; charset=UTF-8' -d @- "$(cat "$dir/webhook")" >/dev/null
    touch "$sent"
    note="$HOME/Documents/Obsidian Vault/Claude/Daily/$today.md"
    [ -d "${note%/*}" ] && { [ -e "$note" ] || cat "${note%/Daily/*}/Templates/Daily.md" > "$note"; printf '\n## PR report\n\n%s\n' "$(cat "$draft")" >> "$note"; } || true
    echo "$today: sent" ;;
esac
