window_files() {
  local f m
  git -C "$1" status --porcelain -uall | cut -c4- | while IFS= read -r f; do
    if [ -f "$1/$f" ]; then
      m=$(stat -f %m "$1/$f")
      if [ "$m" -ge "$since" ] && [ "$m" -lt "$until" ]; then echo "$f"; fi
    fi
  done
}

local_work() {
  local orgs root r owner repo commits files
  orgs=" $(gh api user/orgs --jq '.[].login' | tr '\n' ' ') "
  { cat "$dir/workdirs" 2>/dev/null || echo "$HOME"; } | while IFS= read -r root; do
    find "$root" -maxdepth 4 \( -name Library -o -name node_modules -o \( -name '.?*' ! -name .git \) \) -prune -o -name .git -print 2>/dev/null || true
  done | while IFS= read -r r; do
    r=${r%/.git}
    read -r owner repo < <(git -C "$r" remote get-url origin 2>/dev/null | sed -E 's#\.git$##; s#.*github\.com[:/]([^/]+)/([^/]+)$#\1 \2#') || continue
    [[ "$orgs" == *" $owner "* ]] || continue
    commits=$(git -C "$r" log HEAD --not --remotes --no-merges --since="@$since" --until="@$until" --format=%s 2>/dev/null |
      jq -Rsc 'split("\n") | map(select(length > 0))') || continue
    files=$(window_files "$r" | jq -Rsc 'split("\n") | map(select(length > 0))') || continue
    [ "$commits$files" = "[][]" ] && continue
    jq -nc --arg repo "$repo" --arg branch "$(git -C "$r" branch --show-current)" --argjson c "$commits" --argjson f "$files" \
      '{repo: $repo, branch: $branch, url: null, title: "\($branch) (not pushed)", body: "", status: "in progress",
        commits: $c, files: $f, uncommitted: ($f | length > 0), local: true}'
  done
}
