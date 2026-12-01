# Browser extension: install and use

The extension times the AI chats **you tag** as GSoC work, on ChatGPT, Claude and
Gemini. It counts time only while:
- the tagged chat is the active tab of the focused Chrome window, and
- you've been active in the last 60 seconds.

Every 15 minutes it uploads start and end times. It never reads or sends the chat
itself: it has no access to page content at all, only to the tab's address.

It isn't on the Chrome Web Store yet, so you install it by hand. It takes about two
minutes.

## Install (Chrome, Edge, Brave, Arc)

1. **Download** `gsoc-tracker-extension-<version>.zip` from the repo's
   [Releases](https://github.com/MassGethu/GSOC_Contributor_Tracker/releases) page.
2. **Unzip it** somewhere you'll keep it, such as `Documents`. Chrome loads the
   extension from that folder every time it starts, so don't delete it.
3. Open **`chrome://extensions`** in the address bar. In Edge it's
   `edge://extensions`; in Brave and Arc, `chrome://extensions` works too.
4. Turn on **Developer mode**, the switch in the top-right corner.
5. Click **Load unpacked** and choose the unzipped folder: the one that contains
   `manifest.json`.
6. Click the **puzzle icon** in the toolbar and **pin** "DevForge GSoC Tracker", so its
   icon is always visible.

The settings page opens by itself after install. If it doesn't, right-click the icon
and choose **Options**.

## Connect it

1. On the tracker website, open **Token** and copy your ingest token.
2. In the extension's settings, enter:
   - **Tracker address**: the website's address, such as `https://tracker.example.org`
   - **Ingest token**: paste it
3. Click **Save and test connection**. Chrome asks for permission to talk to the tracker:
   allow it. You should see your GitHub username and your registered repo.

## Tag a chat

1. Open a chat on ChatGPT, Claude or Gemini. A brand-new chat needs one message first,
   so it gets its own address.
2. Click the extension icon, then **Track this chat for GSoC**. If you registered more
   than one repo, pick which one first.

The dot turns violet and the popup shows the time tracked today. Untagged chats are
never timed. To stop, open the popup on that chat and click **Stop tracking this chat**.

The **Today** line at the top of the popup adds up every tagged chat since midnight IST.
**Dashboard** opens the tracker. To check that uploads really arrive, open
**Settings → Token** on the website: each tool shows *Working* once the server has received
data from it.
Time already recorded is kept.

## Check it's working

- The popup's footer says when the last upload happened. **Upload now** sends right
  away instead of waiting for the 15-minute timer.
- The settings page shows the last upload's result and any error in red.

## Update to a new version

Download and unzip the new zip **over the same folder**, replacing its files. Then
click the **reload** arrow on the extension's card in `chrome://extensions`. Your
token and tagged chats are kept.

## Troubleshooting

| You see | Do this |
|---|---|
| "The token wasn't accepted" | Copy the token again from the website. If you regenerated it, the old one stopped working |
| "Accept the privacy page on the tracker website first" | Open the website and accept the privacy page |
| "That repo isn't registered any more" | You removed the repo on the website. Untag the chat and tag it again for your current repo |
| "Couldn't reach the tracker" | Check your internet connection. Nothing is lost: the extension retries every 15 minutes and keeps up to 14 days |
| "Open a chat to tag it" on a chat page | Only ChatGPT, Claude and Gemini chats are supported, and a new chat needs one message first |
| The extension vanished after a restart | You moved or deleted the unzipped folder. Unzip it again and repeat **Load unpacked** |

## Removing it

Click **Remove** on its card in `chrome://extensions`. That deletes its local data
(token, tags, unsent times). Data already on the server stays until you use
**Delete my data** on the website.

## For maintainers: making a release

```bash
python3 scripts/package_extension.py
```

This writes `dist/gsoc-tracker-extension-<version>.zip`, containing only the files
Chrome needs. Bump `version` in `extension/manifest.json` first, then attach the zip to
a GitHub release.
