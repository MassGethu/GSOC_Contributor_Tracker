# Club demo script

About 20 minutes plus questions. Website: https://gsoc-contributor-tracker.vercel.app

The story to tell: **"You keep working the way you already do. The tracker quietly counts
the time, links your PRs and docs, and gives mentors one list of who needs help, without
ever reading your chats or code."**

---

## The day before (about 30 minutes)

Do these in order. Each one fixes something that would otherwise look empty or broken
on the projector.

1. **Create the season.** Go to `/admin/` → **Seasons** → **Add**. Give it a name
   (for example "GSoC 2027"), a start and end date, and add a few milestones (proposal
   deadline, results, coding starts). Without this, the **Season** page says
   "No season set up yet".
2. **Reconnect your Hackatime.** Settings → Hackatime → **Connect Hackatime**. It shows
   as disconnected right now.
3. **Pull fresh data.** In a terminal, in the repo:

   ```bash
   gh workflow run hackatime-sync.yml
   ```

   This also refreshes PRs. GitHub sometimes skips the hourly schedule, so don't rely on
   it the night before. Check it finished with `gh run list --workflow=hackatime-sync.yml --limit 1`.
4. **Add one document** to a PR on your own page (My page → Documentation → Add), from
   a Google Doc shared as "Anyone with the link → Viewer". Wait 15 minutes, or run
   `gh workflow run summaries.yml`, so its AI summary is there for the demo.
5. **Write this week's weekly note** on your page, so the notes card isn't empty.
6. **Prepare a second account** for the student side: a friend's GitHub account, or a
   spare one of yours. Make sure it is **not** a mentor (not staff, no Mentor row).
   Sign it in once, accept privacy and register a repo, so the demo doesn't stall on
   GitHub's sign-in.
7. **Get two browser windows ready:**
   - Window A, a normal window, signed in as **you** (mentor).
   - Window B, a **private/incognito window** (or another Chrome profile) for the
     student account.

   Don't sign in to a second account in the same window. GitHub sign-in fails with
   "Third-Party Login Failure" if that window is already logged in (for example as
   `/admin/`).
8. **Install the extension** in the window you will demo it in, and the **companion**
   on your laptop (follow [SETUP.md](SETUP.md)). Run `gsoc-tracker sync --dry-run`
   once to check it works.
9. **Take screenshots of every page** as a backup in case the Wi-Fi fails.

## 10 minutes before

- Open the site once so it is warm (the first load after a quiet spell is slow).
- Zoom the browser to 125–150% so the back row can read it.
- Close Slack, mail and anything that pops up notifications.
- Have Settings → Token open **only in a tab you won't show**: the token is a password.

---

## The walkthrough

### 1. Why we built it (1 minute)

GSoC mentors need to know who is active and who is stuck, without asking everyone for
reports. Students shouldn't have to fill in timesheets.

### 2. Privacy first (2 minutes): Window B

Open the **Privacy** link at the bottom of any page.

- Say: "Only start and end times leave your laptop. Never chats, prompts, code or file
  names."
- Point out that anyone can delete everything with one button (Settings → Delete my data).

### 3. A student signs up (3 minutes): Window B

Use the prepared student account, or show the steps as they would look:

1. **Continue with GitHub** → **Accept and continue** on privacy.
2. **Settings → Your repo:** type the organisation's repo, for example
   `learningequality/kolibri`. Say: "Not your fork. Forks are matched automatically."
3. **Settings → Token:** for a new student a four-step progress bar sits at the top
   (Sign in, Privacy, Your repo, Connect). Show the tool list below it, with
   **Working / Waiting / Not connected**. Scroll past the token itself, don't show it.

### 4. The three ways time is counted (5 minutes)

**Browser extension** (Window A or B, wherever it is installed):

1. Open a ChatGPT or Claude chat about your GSoC work.
2. Click the extension → **Track this chat for GSoC**. The dot turns violet.
3. Say: "Untagged chats are never timed. It doesn't even have permission to read the
   page, only its address."
4. Click **Upload now**.

**Companion** (terminal, font size up):

```bash
gsoc-tracker sync --dry-run
```

Scroll through the output and say: "This is everything it would send. Just start, end,
the repo and a scrambled id. No messages." Then run `gsoc-tracker sync`.

**Hackatime:** say: "For editor time we use Hackatime, which many of you may already
have. Connect it once on Settings → Hackatime and it's pulled every hour."

Go back to **Settings → Token**: the rows switch to **Working** within about 15 seconds.

### 5. What everyone sees (4 minutes): Window A

1. **Members** (the home page): one row per student, with a day-by-day strip, total
   time split into editor, AI chat and agents, active days, last active and latest PR.
2. Click a student: **their page** shows the activity heatmap, the **journey** (numbered
   milestones, today scrolled into view), PRs, and documentation with the AI summary.
3. **Season**: the timeline and milestones for everyone.

### 6. Asking for help (3 minutes): Window B then A

1. In Window B (student), open **My page** → **Request mentor help**, type something
   like "My dev server won't start after rebasing", → **Send to mentors**.
2. Mention **Weekly notes** next to it: only the student and mentors can read them.
3. Switch to Window A → **Mentor**. The request is **at the top** of the queue, labelled
   **Asked for help**, with the message underneath. Say: "The queue is sorted by who needs attention: help requests first, then
   people who have gone quiet."
4. Click **Reply**, write a short answer. **Also mark it handled** is ticked already.
   Click **Send reply**.
5. Back in Window B, reload **My page**: the reply is there.

### 7. Wrap up (1 minute)

- "Setup takes about 15 minutes. Here's the guide." Share the link to
  [SETUP.md](SETUP.md) (put it in the club group or on a slide as a QR code).
- "Steps 1–4 are for everyone; the extension, companion and Hackatime are optional,
  pick what matches how you work."
- Take questions.

---

## Likely questions

| Question | Answer |
|---|---|
| Can mentors read my chats? | No. The extension can't read pages and the companion only reads timestamps. Nothing else is stored. |
| Does AI-agent time count as me working? | Only the moments **you** typed a message count. Time the agent spends working alone does not. |
| If I use VS Code and ChatGPT at once, is it counted twice? | No. Overlapping times are merged, so an hour is an hour. |
| Who sees my weekly notes? | Only you and the mentors. |
| What if I'm not in GSoC yet? | Register the repo you're contributing to. You can change it later. |
| How do I stop? | Settings → Delete my data, then remove the extension and companion. |

## If something breaks live

| What happens | What to do |
|---|---|
| GitHub sign-in shows "Third-Party Login Failure" | You're in a window already signed in as someone else. Use the private window |
| A tool still says **Waiting** | Click **Check again**. If it stays, show the screenshot and move on: uploads catch up on their own |
| Season page says "No season set up yet" | Show the screenshot, or add the season in `/admin/` on the spot |
| Wi-Fi drops | Use the screenshots. The extension and companion keep unsent times and retry |

## After the demo

- Remove the demo help request and test notes if you don't want them kept: they are on
  the student's page and in `/admin/`.
- If you used a friend's account just for the demo, delete it the same way as before
  (`/admin/` → Users), or have them use Settings → Delete my data.
