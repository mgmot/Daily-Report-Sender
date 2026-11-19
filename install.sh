#!/bin/sh
set -eu
src="$(cd "$(dirname "$0")/files" && pwd)"
dst="$HOME/.config/daily-report"
for cmd in gh jq curl /usr/bin/python3; do command -v "$cmd" >/dev/null || { echo "missing: $cmd (brew install gh jq)"; exit 1; }; done
gh auth status >/dev/null 2>&1 || { echo "run: gh auth login"; exit 1; }
mkdir -p "$dst/state"
cp "$src/report.sh" "$src/review.py" "$src/review.html" "$dst/" && chmod 700 "$dst/report.sh"
[ -f "$dst/projects.json" ] && echo "kept your projects.json" || cp "$src/projects.json" "$dst/"
if [ ! -s "$dst/webhook" ]; then
  printf "Google Chat webhook URL: " && read -r url
  printf '%s\n' "$url" > "$dst/webhook" && chmod 600 "$dst/webhook"
fi
if [ ! -f "$dst/name" ]; then
  printf "Your name for the report header, e.g. Zolo: " && read -r who
  printf '%s\n' "$who" > "$dst/name"
fi
if [ ! -f "$dst/groq_key" ]; then
  printf "Groq API key (Enter to skip, report then uses plain PR titles): " && read -r key
  printf '%s\n' "$key" > "$dst/groq_key" && chmod 600 "$dst/groq_key"
fi

job() {
  label="com.$USER.daily-pr-$1" plist="$HOME/Library/LaunchAgents/com.$USER.daily-pr-$1.plist"
  days=""
  for wd in 1 2 3 4 5; do for t in $3; do
    days="$days<dict><key>Weekday</key><integer>$wd</integer><key>Hour</key><integer>${t%:*}</integer><key>Minute</key><integer>${t#*:}</integer></dict>"
  done; done
  cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$dst/report.sh</string><string>$2</string></array>
  <key>StartCalendarInterval</key><array>$days</array>
  <key>StandardOutPath</key><string>$dst/$1.log</string>
  <key>StandardErrorPath</key><string>$dst/$1.log</string>
</dict></plist>
PLIST
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist"
}
job review review "16:40"
job report send "17:00 17:10"
echo "installed. Preview today's report: $dst/report.sh --dry-run"
