# Deploying staging: Vercel + Supabase + GitHub Actions

| Piece | Does what | Cost |
|---|---|---|
| **Vercel** (Hobby) | Runs Django (API, admin, dashboard). Deploys `main` on every push. | Free (non-commercial) |
| **Supabase** (free) | Postgres database only — Django does auth, so ignore Supabase Auth/Storage | Free (500 MB) |
| **GitHub Actions** | Runs migrations on push, and `sync_hackatime` every hour | Free (public repo) |

Everything here is already in the repo: `backend/vercel.json`, `backend/vercel_build.py`,
`backend/.python-version`, `.github/workflows/migrate.yml`, `.github/workflows/hackatime-sync.yml`.
You only create the accounts and paste in secrets. Takes about 20 minutes.

## 1. Supabase: create the database

1. Sign up at supabase.com → **New project**.
   - **Region: South Asia (Mumbai)**, so it sits next to the Vercel functions
     (`bom1` in `vercel.json`).
   - Set a strong database password and save it — it goes into the connection strings.
2. Project → **Connect** (top bar). Copy two connection strings and put your password in:

   | Which | Looks like | Used by |
   |---|---|---|
   | **Transaction pooler** | `postgresql://postgres.<ref>:<password>@aws-0-ap-south-1.pooler.supabase.com:6543/postgres` | the app on Vercel (serverless) |
   | **Session pooler** | same host, port **5432** | GitHub Actions (migrations, hourly sync) and your laptop |

   Add `?sslmode=require` to the end of both. Don't use the **Direct connection**
   (`db.<ref>.supabase.co`): on the free plan it's IPv6-only, and GitHub's runners
   can't reach it.

Keep both strings private — they contain the password.

## 2. A secret key and an encryption salt

Run this twice — once for each:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
```

- `DJANGO_SECRET_KEY` — Django's secret key.
- `DJANGO_FIELD_ENCRYPTION_SALT` — with the secret key, encrypts stored Hackatime tokens.

Use the same two values in Vercel and GitHub (steps 4 and 5). **Changing either later
makes stored Hackatime tokens unreadable** (students would have to reconnect).

## 3. GitHub: an OAuth app for "Sign in with GitHub"

GitHub → **Settings → Developer settings → OAuth Apps → New OAuth App**:

| Field | Value |
|---|---|
| Application name | `DevForge GSoC Tracker` |
| Homepage URL | `https://<your-project>.vercel.app/dashboard/privacy/` |
| Authorization callback URL | `https://<your-project>.vercel.app/accounts/github/login/callback/` |

Copy the **Client ID**, then **Generate a new client secret** and copy it (GitHub shows it
once). The tracker requests no scopes, so students only share their public profile.

### 3b. Hackatime: an OAuth app for "Connect Hackatime"

Sign in at hackatime.hackclub.com → **hackatime.hackclub.com/oauth/applications → New
Application**:

| Field | Value |
|---|---|
| Name | `DevForge GSoC Tracker` |
| Redirect URI | `https://<your-project>.vercel.app/dashboard/settings/hackatime/callback/` |
| Scopes | `read` only |
| Confidential | **on** (the secret stays on the server) |

Copy the **Client ID** (UID) and **Client Secret**. New apps show students an
"unverified app" notice on the consent screen; Hack Club verifies apps on request via
their Slack. Until these are set, the Hackatime page says it isn't set up yet.

## 4. Vercel: create the project

1. vercel.com → **Add New → Project** → import `MassGethu/GSOC_Contributor_Tracker`.
2. **Root Directory: `backend`**. Vercel should detect Django from `manage.py`.
3. Make sure **"Include files outside the root directory in the Build Step"** is **on**
   (Project Settings → Build and Deployment). The build copies `../core/` into the app;
   if this is off, the build stops with a message saying so.
4. **Environment Variables** — set for **Production**:

   | Name | Value |
   |---|---|
   | `DJANGO_SECRET_KEY` | from step 2 |
   | `DJANGO_FIELD_ENCRYPTION_SALT` | from step 2 |
   | `DATABASE_URL` | Supabase **transaction pooler** string (port 6543) |
   | `DJANGO_ALLOWED_HOSTS` | `.vercel.app` (add `tracker.<club-domain>` later) |
   | `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://*.vercel.app` |
   | `GITHUB_OAUTH_CLIENT_ID` | from step 3 |
   | `GITHUB_OAUTH_CLIENT_SECRET` | from step 3 |
   | `HACKATIME_OAUTH_CLIENT_ID` | from step 3b |
   | `HACKATIME_OAUTH_CLIENT_SECRET` | from step 3b |
   | `CLUB_SITE_ORIGIN` | club site URL, e.g. `https://devforge.example` (B6; can wait) |

   Use these names exactly. Django only reads `DATABASE_URL`: under any other name
   (say `SUPABASE_TRANSACTION_URL`) it quietly falls back to SQLite, which can't work
   on Vercel, so every page that reads the database returns 500.

5. **Deploy**. Vercel applies variables only to **new** deployments: after adding or
   changing one, use Deployments → ⋯ → **Redeploy**.

Only `main` deploys (`git.deploymentEnabled` in `vercel.json`), so builders' branches
don't create preview deployments that would fail without these secrets.

## 5. GitHub: secrets for the workflows

From the repo folder (each command asks for the value; nothing is echoed):

```bash
gh secret set DJANGO_SECRET_KEY
```
```bash
gh secret set DJANGO_FIELD_ENCRYPTION_SALT
```
```bash
gh secret set SUPABASE_SESSION_DATABASE_URL
```

Use the **session pooler** string (port 5432). Until all three exist, the workflows skip
with a notice instead of failing, and the run still shows a green tick. So after setting
them, check that the latest *Migrate staging DB* run's log says `Applying …` or
`No migrations to apply`, not the skip notice. The hourly sync needs no Hackatime secret: it uses each
student's stored token, which these two keys decrypt.

## 6. Create the tables and an admin user

```bash
gh workflow run "Migrate staging DB"
```

After that, it runs by itself whenever `backend/` changes on `main`. Then create your
admin login, running Django on your laptop against Supabase (session pooler string):

```bash
cd backend && DATABASE_URL='<session pooler string>' DJANGO_DEBUG=1 python manage.py createsuperuser
```

## 7. Check it

```bash
curl https://<your-project>.vercel.app/healthz/
```

`{"status": "ok"}` means Django, the shared `core/` and the database all work. A 500
with `"core missing"` means step 4.3 is off; `"database unreachable"` means
`DATABASE_URL` is missing, misnamed or wrong (step 4.4), or you haven't redeployed since
setting it. The traceback is in Vercel → Logs. Then open `https://<your-project>.vercel.app/admin/`
and log in.

Wednesday's gate (`curl` to staging ingest returns 201) needs B2 merged first.

**Hackatime:** sign in, open **Hackatime** in the nav and connect. The first pull runs
right away; your last 7 days of editor time in the registered project should show up in
admin under *Activity intervals* (source `hackatime`). After that, `gh workflow run
"Hackatime sync"` or wait for :17 past the hour.

## 8. Documentation uploads (D1)

PR documentation PDFs go to a **private** Supabase Storage bucket. Until this is done, the
upload form says it isn't set up yet; nothing else is affected.

1. Supabase → **Storage → New bucket**. Name **`docs`**, **Public bucket: off**. Under
   additional configuration, set **file size limit 10 MB** and **allowed MIME types
   `application/pdf`**. Don't skip this: the signed upload URLs we hand to browsers don't
   carry a size limit themselves, so the bucket is what stops a 1 GB upload. (The server
   still checks every file afterwards and deletes anything that isn't a valid PDF.)
2. Supabase → **Project Settings → API**: copy the **Project URL** and the **service_role**
   key (under "Project API keys"; not the `anon` key). The service role key can read and
   write everything in the project, so it only ever goes into Vercel, never into the browser,
   a commit or a chat.
3. Vercel → Environment Variables (Production):

   | Name | Value |
   |---|---|
   | `SUPABASE_URL` | the Project URL, e.g. `https://<ref>.supabase.co` |
   | `SUPABASE_SERVICE_ROLE_KEY` | the service_role key |

   Then redeploy.
4. Check: on your own member page, upload a PDF bigger than 4.5 MB, open it, delete it.
   The bucket in Supabase should be empty again afterwards.

## Things to know

- **Pausing:** Supabase pauses free projects after about 7 days of low activity (it
  emails a warning first; you restore it from the dashboard). The hourly Hackatime sync
  keeps it active.
- **Size:** 500 MB is years of intervals for ~40 students.
- **Migrations and deploys run side by side.** On a push that changes models, the app may
  run against the old schema for a minute until the migrate workflow finishes.
- **Hourly sync** runs `sync_hackatime` at :17 past each hour. A red run means Hackatime
  was down or changed its API for at least one student; the log names who. Run it by hand: `gh workflow run "Hackatime sync"`. GitHub pauses scheduled
  workflows after 60 days with no repo activity; re-enable it in the Actions tab.
- **Custom domain** (`tracker.<club-domain>`): add it in Vercel → Domains, point DNS at
  Vercel, then add it to `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`.
- **Fallback:** Railway (~$5/month) runs the same code with `gunicorn config.wsgi`
  (see backend/README.md → Deploying) and has its own cron.
