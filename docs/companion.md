# Companion: install and hourly sync

The companion is a small command-line tool. Once an hour it reads your **Codex** and
**Claude Code** logs, finds the times **you typed a message** in a session that ran
inside your GSoC repo (or your fork of it), and uploads those times. It never uploads
messages, prompts, file names, paths or session IDs. To check this for yourself, run
`gsoc-tracker sync --dry-run`.

You need:
- Python 3.10 or newer
- git (check with `git --version`)
- your **ingest token** from the tracker website's **Token** page

## 1. Install

Install with [pipx](https://pipx.pypa.io), which keeps the tool in its own environment.
Install it from the repo **root** (not `companion/`), because the tool needs the shared
`core/` package that lives there.

**macOS**

```bash
brew install pipx && pipx ensurepath
```
```bash
pipx install git+https://github.com/MassGethu/GSOC_Contributor_Tracker
```

**Linux**

```bash
python3 -m pip install --user pipx && python3 -m pipx ensurepath
```
```bash
pipx install git+https://github.com/MassGethu/GSOC_Contributor_Tracker
```

**Windows** (PowerShell)

```powershell
py -m pip install --user pipx; py -m pipx ensurepath
```
```powershell
pipx install git+https://github.com/MassGethu/GSOC_Contributor_Tracker
```

Close and reopen the terminal after `ensurepath`, then check the install with
`gsoc-tracker --version`.

To update later, run `pipx upgrade gsoc-tracker`.

## 2. Log in

```bash
gsoc-tracker login --server https://gsoc-contributor-tracker.vercel.app
```

When asked, paste your token. It won't show as you type. If it works, you'll see your
GitHub username and your registered repo.

## 3. Check what it would send

```bash
gsoc-tracker sync --dry-run
```

This prints the exact requests, and nothing is sent. (It still asks the tracker which
repo you registered, so you need to be online and logged in.) Check that:
- every `"repo"` is your GSoC repo
- each interval has only `start`, `end`, `kind` and `ref`

The summary line tells you how many sessions from other folders were ignored. Run your
first real sync with `gsoc-tracker sync`. Then open the website's **Token** page: the
Companion row should say **Working**.

Run `gsoc-tracker sync` again and it says `Nothing new since the last sync`: it only
uploads what changed, so running it often is fine.

## 4. Sync every hour

Pick your system. Each option runs `gsoc-tracker sync` hourly and appends its output to
`~/.gsoc-tracker/sync.log`. A missed hour is fine: the next run catches up on anything
from the last 14 days.

### macOS (launchd)

Copy and paste this whole block into Terminal. It writes the schedule with the full path
to `gsoc-tracker` filled in:

```bash
mkdir -p ~/Library/LaunchAgents ~/.gsoc-tracker && cat > ~/Library/LaunchAgents/club.devforge.gsoc-tracker.plist <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>club.devforge.gsoc-tracker</string>
  <key>ProgramArguments</key><array><string>$(command -v gsoc-tracker)</string><string>sync</string></array>
  <key>StartInterval</key><integer>3600</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME/.gsoc-tracker/sync.log</string>
  <key>StandardErrorPath</key><string>$HOME/.gsoc-tracker/sync.log</string>
</dict></plist>
EOF
```

Then turn it on:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/club.devforge.gsoc-tracker.plist
```

It runs once straight away. To check it, run
`launchctl print gui/$(id -u)/club.devforge.gsoc-tracker | grep -E "runs|last exit code"`:
you want `last exit code = 0`, and `~/.gsoc-tracker/sync.log` shows what it did. Each
run there starts with a line like `--- 2026-12-02 10:00 +0530 gsoc-tracker sync`.

If `bootstrap` says `Bootstrap failed: 5: Input/output error`, the schedule is already
on; you don't need to run it again (and you don't need root).

To stop it, run `launchctl bootout gui/$(id -u)/club.devforge.gsoc-tracker`. That stops
it until you next log in; to remove it for good, also delete the file:
`rm ~/Library/LaunchAgents/club.devforge.gsoc-tracker.plist`.

### Linux (cron)

```bash
mkdir -p ~/.gsoc-tracker && (crontab -l 2>/dev/null; echo "17 * * * * $(command -v gsoc-tracker) sync >> $HOME/.gsoc-tracker/sync.log 2>&1") | crontab -
```

To check it, run `crontab -l`. To stop it, run `crontab -e` and delete the line.

### Windows (Task Scheduler)

In PowerShell:

```powershell
$exe = (Get-Command gsoc-tracker).Source
New-Item -ItemType Directory -Force "$HOME\.gsoc-tracker" | Out-Null
schtasks /Create /F /SC HOURLY /TN "GSoC Tracker sync" /TR "cmd /c `"`"$exe`" sync >> `"$HOME\.gsoc-tracker\sync.log`" 2>&1`""
```

To check it, run `schtasks /Query /TN "GSoC Tracker sync"`, or open Task Scheduler. To
stop it, run `schtasks /Delete /TN "GSoC Tracker sync" /F`.

The task runs only while you're logged in, which is when you'd be using an agent anyway.

## Troubleshooting

| You see | Do this |
|---|---|
| `Not logged in` | `gsoc-tracker login --server https://gsoc-contributor-tracker.vercel.app` |
| `That token wasn't accepted` | Copy the token again from the website, then run `gsoc-tracker login --server https://gsoc-contributor-tracker.vercel.app`. If you regenerated it, the old one stops working |
| `Couldn't reach the tracker at …` | You're offline or the tracker is down. Nothing is lost: the next sync catches up |
| `Nothing new since the last sync` | Normal: everything you did is already uploaded |
| `No recent Codex, Claude Code or Antigravity sessions found` | You haven't used Codex, Claude Code or Antigravity in the last 14 days, or not as this user |
| `Accept the privacy page on the website first` | Open the website, read the privacy page, tick the box |
| `0 session(s) in your GSoC repo` | Your sessions ran in a folder whose git remotes don't include your registered repo or `<your username>/<repo name>`. Check with `git remote -v` in that folder |
| `compressed Codex file(s) skipped` | Your Python is missing `zstandard`. Run `pipx reinstall gsoc-tracker`, or ignore it: only sessions 10–14 days old are affected |
| Nothing in `sync.log` | The schedule isn't running. Check it with the commands in step 4, and that `gsoc-tracker sync` works when you run it yourself |

## Removing it

1. Stop the schedule (see step 4 for your system). On macOS, also delete
   `~/Library/LaunchAgents/club.devforge.gsoc-tracker.plist`, or it starts again when
   you next log in.
2. Run `gsoc-tracker logout`, then `pipx uninstall gsoc-tracker`.
3. Delete the `~/.gsoc-tracker` folder.

Your data on the server stays until you use **Delete my data** on the website.
