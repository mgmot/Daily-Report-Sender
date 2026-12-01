ask_claude() {
  command -v claude >/dev/null || return 1
  local cfg; cfg=$(cat "$dir/claude_config_dir" 2>/dev/null || true); [ -z "$cfg" ] || export CLAUDE_CONFIG_DIR="$cfg"
  (cd "$dir/state" && perl -e 'alarm 120; exec @ARGV' claude -p --model haiku --tools "" --no-session-persistence \
    --setting-sources "" --strict-mcp-config --disable-slash-commands --output-format json \
    --system-prompt "Reply with only the JSON object the user asks for." <<<"$1") |
    jq -er 'select(.is_error | not) | .result | sub("^```(json)?\\s*"; "") | sub("\\s*```$"; "")'
}

ask_groq() {
  local key
  key=$(tr -d '[:space:]' 2>/dev/null < "$dir/groq_key") || return 1
  [ -n "$key" ] || return 1
  jq -n --arg text "$1" '{model: "openai/gpt-oss-120b", response_format: {type: "json_object"}, messages: [{role: "user", content: $text}]}' |
    curl -fsS --max-time 60 -H "Authorization: Bearer $key" -H 'Content-Type: application/json' -d @- \
      "https://api.groq.com/openai/v1/chat/completions" | jq -er '.choices[0].message.content'
}

polish() {
  local text valid
  text=$(jq -rn --rawfile p "$dir/prompt.txt" --arg prev "$(cat "$dir/state/draft-$prev.txt" 2>/dev/null)" \
    --arg prs "$(jq -c 'map({title, body, status, commits, issues, files: (.files // [])[:40], size, local, uncommitted})' <<<"$1")" \
    '$p + "\nPrevious report:\n" + $prev + "\n\nPull requests (JSON):\n" + $prs')
  valid='.items | if length == $n and all(.summary | type == "string") then map({summary, details: (.details // [])}) else error end'
  ask_claude "$text" | jq -ec --argjson n "$(jq length <<<"$1")" "$valid" ||
    ask_groq "$text" | jq -ec --argjson n "$(jq length <<<"$1")" "$valid"
}
