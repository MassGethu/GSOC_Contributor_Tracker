# Student guide: set up and use the GSoC Tracker

About 15 minutes, once. You need a GitHub account and Chrome (or Edge, Brave, Arc).

**Tracker:** https://gsoc-contributor-tracker.vercel.app

**What is collected:** only the start and end times of your work. Never your chats,
prompts, code, file names or folder paths.

| Part | Counts | Who needs it |
|---|---|---|
| **Website** (1–4) | Your PRs, your page, weekly notes, mentor help | Everyone |
| **Browser extension** (5) | Time in ChatGPT, Claude or Gemini chats you tag as GSoC | If you use AI chats |
| **Companion** (6) | Time you spend typing to Claude Code, Codex or Antigravity in your GSoC repo | If you use coding agents |
| **Hackatime** (7) | Time in your editor (VS Code, Antigravity, JetBrains…) | Recommended for everyone |

Do 1–4 first, then whichever of 5–7 match how you work.

---

## 1–4. Website

1. **Sign in:** open the tracker and click **Continue with GitHub**.
2. **Privacy page:** read it, tick the box, click **Accept and continue**.
3. **Register your repo:** type the **organisation's** repo, not your fork
   (e.g. `learningequality/kolibri`); your fork is matched automatically. Leave
   *Hackatime project* empty unless your local folder has a different name. Click **Register repo**.
4. **Copy your token** on **Settings → Token**. Treat it like a password. If it leaks, click
   **Regenerate token** and paste the new one into your tools. This page shows **Working**
   next to each tool once its first upload arrives.

## 5. Browser extension (AI chats)

**Install**

1. Download the newest `gsoc-tracker-extension-….zip` from
   [Releases](https://github.com/MassGethu/GSOC_Contributor_Tracker/releases/latest).
2. Unzip it into a folder you'll keep (e.g. `Documents/gsoc-extension`). Chrome loads it
   from there, so don't delete it.
3. Open `chrome://extensions` (Edge: `edge://extensions`), switch on **Developer mode**,
   click **Load unpacked** and pick the folder that contains `manifest.json`.
4. Pin "DevForge GSoC Tracker" from the puzzle icon.

**Link:** in its settings page (right-click the icon → **Options**), enter the tracker
address `https://gsoc-contributor-tracker.vercel.app` and your token, then click
**Save and test connection** and **Allow**. You should see your GitHub name and repo.

**Use:** open a ChatGPT, Claude or Gemini chat (a new chat needs one message first), click
the icon, then **Track this chat for GSoC**. Only tagged chats count, and only while that
tab is in front and you're active. It uploads every 15 minutes; **Upload now** sends straight
away. **Stop tracking this chat** untags it.

**Update:** unzip the new version over the same folder, then click the reload arrow on its
card in `chrome://extensions`. Your token and tags are kept.

## 6. Companion (coding agents)

A small command-line tool. Once an hour it finds the times **you typed** to Claude Code,
Codex or Antigravity in your GSoC repo (or your fork) and uploads only those times. Time the
agent spends working alone doesn't count. Claude Code run from the Claude desktop app counts too.

You need Python 3.10+ and git (`python3 --version`, `git --version`).

**Install pipx**, then close and reopen the terminal:

```bash
brew install pipx && pipx ensurepath                                # macOS
```
```bash
python3 -m pip install --user pipx && python3 -m pipx ensurepath    # Linux
```
```powershell
py -m pip install --user pipx; py -m pipx ensurepath                # Windows (PowerShell)
```

**Install and link the companion:**

```bash
pipx install git+https://github.com/MassGethu/GSOC_Contributor_Tracker
```
```bash
gsoc-tracker login --server https://gsoc-contributor-tracker.vercel.app
```

Paste your token when asked (it stays hidden). You should see your GitHub name and repo.

**Check, then send:**

```bash
gsoc-tracker sync --dry-run
```

This prints exactly what would be sent and sends nothing: every `"repo"` should be your GSoC
repo, and each interval should have only `start`, `end`, `kind` and `ref`. If it looks right,
run `gsoc-tracker sync`. Running it again is harmless: it only sends what changed.

**Run it every hour** (output goes to `~/.gsoc-tracker/sync.log`; a missed hour catches up
later):

macOS: paste this whole block, then the `launchctl` line.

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
```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/club.devforge.gsoc-tracker.plist
```

(`Bootstrap failed: 5` means it's already on.)

Linux:

```bash
mkdir -p ~/.gsoc-tracker && (crontab -l 2>/dev/null; echo "17 * * * * $(command -v gsoc-tracker) sync >> $HOME/.gsoc-tracker/sync.log 2>&1") | crontab -
```

Windows (PowerShell; runs while you're logged in):

```powershell
$exe = (Get-Command gsoc-tracker).Source
New-Item -ItemType Directory -Force "$HOME\.gsoc-tracker" | Out-Null
schtasks /Create /F /SC HOURLY /TN "GSoC Tracker sync" /TR "cmd /c `"`"$exe`" sync >> `"$HOME\.gsoc-tracker\sync.log`" 2>&1`""
```

**Update:** `pipx upgrade gsoc-tracker`.

## 7. Hackatime (editor time)

1. Make a free account at https://hackatime.hackclub.com and install its plugin for your editor.
2. On the tracker, open **Settings → Token** (the **Connect** step while you're still setting up),
   click **Connect Hackatime** and approve.
3. The first sync arrives within the hour.

---

## Every week (2 minutes)

On **My page**:

- **Weekly notes:** what you did. Only you and the mentors see them.
- **Documentation:** add a Google Doc for a PR or weekly report. In the doc, set
  **Share → Anyone with the link → Viewer** first.
- **Request mentor help** when you're stuck. It goes to the top of the mentors' list.

## Problems

First check **Settings → Token**: each tool you set up should say **Working**.

| You see | Fix |
|---|---|
| "The token wasn't accepted" | Copy the token again. If you regenerated it, the old one stopped working (companion: run `gsoc-tracker login` again) |
| "Accept the privacy page first" | Open the website and accept it |
| Extension: "Open a chat to tag it" | Only ChatGPT, Claude and Gemini chats work; a new chat needs one message first |
| Extension: "That repo isn't registered any more" | Untag the chat and tag it again for your current repo |
| Extension vanished after a restart | You moved or deleted its folder. Unzip again and **Load unpacked** again |
| "Couldn't reach the tracker" | You're offline or it's down. Nothing is lost; the next upload catches up (up to 14 days) |
| `gsoc-tracker: command not found` | Close and reopen the terminal after `pipx ensurepath` |
| `0 session(s) in your GSoC repo` | The agent ran in a folder whose `git remote -v` doesn't include your registered repo or your fork |
| `No recent … sessions found` | You haven't used a coding agent in the last 14 days, or not as this user |
| `compressed Codex file(s) skipped` | Run `pipx reinstall gsoc-tracker` (only 10–14-day-old sessions are affected) |
| Nothing in `~/.gsoc-tracker/sync.log` | The hourly schedule isn't running. Redo its step, and check `gsoc-tracker sync` works by hand |
| Hackatime shows nothing | The Hackatime project name must match the project your Hackatime dashboard shows (usually your folder's name). To change it, remove the repo on **Settings → Repo** and register it again |

Still stuck? Ask in the club group. Never paste your token there.

## Leaving

1. Settings → **Delete my data** removes everything the server has about you.
2. Remove the extension in `chrome://extensions`.
3. Stop the schedule:
   - macOS: `launchctl bootout gui/$(id -u)/club.devforge.gsoc-tracker`, then
     `rm ~/Library/LaunchAgents/club.devforge.gsoc-tracker.plist`
   - Linux: `crontab -e` and delete the line
   - Windows: `schtasks /Delete /TN "GSoC Tracker sync" /F`
4. Run `gsoc-tracker logout`, then `pipx uninstall gsoc-tracker`. Delete `~/.gsoc-tracker`.
