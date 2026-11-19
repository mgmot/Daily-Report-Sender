# Daily PR report

Every weekday at 5:00 PM your Mac posts a short report of your GitHub pull requests to Google Chat. At 4:40 PM a local page opens so you can edit the draft before it goes out.

```
11.18 Report:

*Mot Dashboard*
- Showed each bonus's own banner on detail pages (done)
- Enabled cent account trading and added account suffix to symbols (in review)

*Mot Landing*
- Upgraded Next.js to version 16.4.6 (done)
```

## How it works

| Time | What happens |
| :- | :- |
| 4:40 PM | Builds the draft. If any PR is still open, the review page opens now; otherwise at 4:50. |
| 4:40–5:05 | Review page (localhost): edit the text, **Send now**, **Regenerate** or **Skip today**. Edits save as you type. |
| 5:00 PM | Sends your edited draft, or builds a fresh one if you didn't edit. Does nothing if you already sent or skipped. |
| 5:10 PM | Tries again if 5:00 failed (e.g. GitHub was down). Does nothing if it was sent. |

**When something fails** (GitHub down, login expired, Chat webhook rejected) you get a macOS notification instead of a silently empty report. Details are in `report.log` / `review.log`.

**No PRs today?** The review page still opens at 4:50 with just the header, so you can type what you did (meetings, research). If you don't type anything, nothing is sent.

**Which PRs count.** The day runs from 5 PM of the previous workday to 5 PM today. Monday looks back to Friday. A PR is in the report if you authored or are assigned to it and either it was merged in that window or it has a commit by you in that window. Comments or reviews alone don't count.

**Status.**

| Status | Rule |
| :- | :- |
| done | merged in the window |
| in review | open, not a draft |
| in progress | open draft PR, or a branch linked to an open issue (from `gh issue develop` or the issue's **Create a branch**) that has your commits in the window and no PR yet. The line uses the issue title and links to the issue. |

Inside each project, lines are ordered done → in review → in progress.

**Wording.** If you add a Groq API key, an AI model rewrites each PR title into one clear line based on that day's commit messages. It also sees your previous report so it doesn't repeat a line word for word; work with nothing new to say starts with "Continued:". Without a key, the report uses the PR titles as they are.

**Header.** `11.19 Report (Zolo):` with the name you give the installer. Leave it empty for plain `11.19 Report:`.

**Company data.** With a Groq key, your PR titles, descriptions and commit messages go to Groq, a third-party AI service. Check that your team is fine with that before adding a key.

## Install (macOS)

You need [GitHub CLI](https://cli.github.com) logged in (`gh auth login`) and `jq` (`brew install gh jq`).

1. Get a webhook for the Google Chat space: space name → **Apps & integrations** → **Webhooks** → **Add webhook**, then copy the URL.
2. Optional: create a free key at [console.groq.com/keys](https://console.groq.com/keys).
3. Run the installer and paste the webhook, your name and the key when asked:

   ```
   sh install.sh
   ```

4. Check it without sending anything:

   ```
   ~/.config/daily-report/report.sh --dry-run
   ```

Running `install.sh` again updates the scripts and keeps your webhook, name, key and project names.

## Files in `~/.config/daily-report`

| File | What it is |
| :- | :- |
| `report.sh` | Builds, reviews and sends the report |
| `review.py`, `review.html` | The 4:40 review page |
| `projects.json` | Repo name → heading, e.g. `"frontend-motforex-dashboard": "Mot Dashboard"`. Repos not listed show their raw name. |
| `name` | Your name for the header (optional) |
| `webhook`, `groq_key` | Your secrets. Never share or commit them. |
| `state/` | Today's draft and sent/skipped markers, kept 7 days |
| `report.log`, `review.log` | Output of the scheduled jobs |

## Commands

| Command | What it does |
| :- | :- |
| `report.sh --dry-run` | Prints today's report. Sends nothing, changes nothing. |
| `REPORT_DATE=2026-11-18 report.sh --dry-run` | Same for an earlier day |
| `report.sh draft` | Rebuilds today's draft (overwrites your edits) |
| `report.sh review` | Opens the review page now |
| `report.sh` | Sends now. **Posts to the real chat.** |

## Troubleshooting

- **"no PRs" but you worked today**: run `gh api user --jq .login`. If it fails, run `gh auth login` again. A PR with no new commit from you today and not merged today is left out on purpose.
- **Nothing sent at 5 PM**: if the Mac was asleep, launchd runs the job when it wakes; if it was shut down, the job is skipped. Check `report.log`.
- **Review page didn't open**: check `review.log`. It only opens on weekdays and only if there's something to report.
- **Stop it**: `launchctl bootout gui/$(id -u)/com.$USER.daily-pr-report` (and `…daily-pr-review`).

## Limits

- The 5 PM cutoff and the `+08:00` timezone are fixed in `report.sh`.
- Branches without a PR count only when they're linked to an open issue you're involved in. Local, unpushed commits aren't tracked.
