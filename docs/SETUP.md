# Set up the GSoC Tracker (students)

About 15 minutes, once. You need a laptop, a GitHub account, and Chrome (or Edge, Brave
or Arc).

**Tracker website:** https://gsoc-contributor-tracker.vercel.app

**What is collected:** only the start and end times of your work. Never your chats,
prompts, code, file names or folder paths.

| Part | What it counts | Do you need it? |
|---|---|---|
| **Website** (steps 1–4) | Your PRs, your page, weekly notes, mentor help | **Yes, everyone** |
| **Browser extension** (step 5) | Time in ChatGPT, Claude or Gemini chats you tag as GSoC | If you use AI chats for GSoC |
| **Companion** (step 6) | Time you spend typing to Claude Code, Codex or Antigravity in your GSoC repo | If you use Claude Code, Codex or Antigravity's agent |
| **Hackatime** (step 7) | Time in your code editor (VS Code, Antigravity, JetBrains…) | Recommended for everyone |

Do steps 1–4 first. Then do whichever of 5–7 match how you work.

---

## 1. Sign in

1. Open https://gsoc-contributor-tracker.vercel.app
2. Click **Continue with GitHub** and approve.

## 2. Accept the privacy page

Read it (it is short), tick the box, then click **Accept and continue**.

## 3. Register your GSoC repo

1. Under **Upstream repository**, type the **organisation's** repo, not your fork.
   Example: `learningequality/kolibri`. Your fork is matched automatically.
2. Leave **Hackatime project** empty unless your project folder has a different name
   from the repo.
3. Click **Register repo**.

## 4. Copy your token

You land on **Settings → Token**. Click **Copy**.

Treat the token like a password: don't post it in a group chat or share your screen while
it shows. If it leaks, click **Regenerate token** and paste the new one into your tools.

Keep this page open. Each tool shows **Working** here once its first upload has arrived.

---

## 5. Browser extension (AI chats)

**Install (2 minutes)**

1. Download the newest `gsoc-tracker-extension-….zip` from
   https://github.com/MassGethu/GSOC_Contributor_Tracker/releases/latest
2. Unzip it into a folder you will keep, such as `Documents/gsoc-extension`.
   Don't delete the folder afterwards: Chrome loads the extension from it.
3. Go to `chrome://extensions` (in Edge: `edge://extensions`).
4. Switch on **Developer mode** (top right).
5. Click **Load unpacked** and pick the unzipped folder (the one with `manifest.json`
   inside).
6. Click the puzzle icon in the toolbar and **pin** "DevForge GSoC Tracker".

**Link it**

1. Its settings page opens by itself. If it doesn't, right-click the icon and choose
   **Options**.
2. **Tracker address:** `https://gsoc-contributor-tracker.vercel.app`
3. **Ingest token:** paste your token.
4. Click **Save and test connection**, and **Allow** when Chrome asks. You should see
   your GitHub name and your repo.

**Use it**

1. Open a chat on ChatGPT, Claude or Gemini (a new chat needs one message first).
2. Click the extension icon, then **Track this chat for GSoC**.
3. Only tagged chats count, and only while that tab is in front and you are active.
   Uploads happen every 15 minutes; **Upload now** sends straight away.

## 6. Companion (Claude Code, Codex and Antigravity)

You need Python 3.10+ and git. Check in a terminal: `python3 --version` and
`git --version`.

**Install**

macOS:

```bash
brew install pipx && pipx ensurepath
```

Linux:

```bash
python3 -m pip install --user pipx && python3 -m pipx ensurepath
```

Windows (PowerShell):

```powershell
py -m pip install --user pipx; py -m pipx ensurepath
```

**Close the terminal and open a new one**, then on any system:

```bash
pipx install git+https://github.com/MassGethu/GSOC_Contributor_Tracker
```

**Link it**

```bash
gsoc-tracker login --server https://gsoc-contributor-tracker.vercel.app
```

Paste your token when asked (it stays hidden while you paste). You should see your
GitHub name and your repo.

**Check, then send**

```bash
gsoc-tracker sync --dry-run
```

This shows exactly what would be sent (only times) and sends nothing. If it looks right:

```bash
gsoc-tracker sync
```

**Make it run every hour:** follow step 4 of [companion.md](companion.md#4-sync-every-hour)
for your system. It is one copy-paste.

## 7. Hackatime (editor time)

1. Make a free account at https://hackatime.hackclub.com and follow its setup to install
   the plugin for your editor.
2. On the tracker, open **Settings → Hackatime** and click **Connect Hackatime**.
   Approve on the Hackatime page that opens.
3. The first sync arrives within the hour.

---

## Every week (2 minutes)

On **My page** (top bar):

- **Weekly notes:** what you did this week. Only you and the mentors can see it.
- **Documentation:** add a Google Doc for a PR or a weekly report. In the doc, click
  **Share → Anyone with the link → Viewer** first, then paste the link.
- **Request mentor help:** when you are stuck. Mentors see it at the top of their list.

## Is it working?

Open **Settings → Token**. Each tool you set up should say **Working**.

| Problem | Fix |
|---|---|
| "The token wasn't accepted" | Copy the token again from Settings → Token. If you regenerated it, the old one stopped working |
| "Accept the privacy page first" | Open the website and accept the privacy page |
| Extension says "Open a chat to tag it" | Only ChatGPT, Claude and Gemini chats work, and a new chat needs one message first |
| Extension disappeared after a restart | You moved or deleted the unzipped folder. Unzip again and **Load unpacked** again |
| `gsoc-tracker: command not found` | Close and reopen the terminal after `pipx ensurepath` |
| `0 session(s) in your GSoC repo` | Claude Code, Codex or Antigravity ran in a folder that isn't a clone of your GSoC repo or your fork. Check with `git remote -v` in that folder |
| Hackatime shows nothing | The project name must match the folder you open in your editor. Check it on Settings → Hackatime |

More detail: [extension.md](extension.md) · [companion.md](companion.md).
Ask in the club group if you're stuck. Never paste your token there.

## Leaving

Settings → **Delete my data** removes everything the server has about you. Then remove
the extension in `chrome://extensions` and run `pipx uninstall gsoc-tracker`.
