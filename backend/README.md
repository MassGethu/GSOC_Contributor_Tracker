# Backend (Django + DRF)

Implements [docs/API.md](../docs/API.md): ingest, the dashboard, mentor pages, and the hourly
Hackatime / GitHub syncs. Needs Python 3.12+.

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate    # from the repo root
pip install -r backend/requirements.txt
cd backend
cp .env.example .env              # DEBUG on, dev secret key
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver        # /dashboard/, /admin/, /healthz/
pytest
```

The shared time logic is imported as `from core.intervals import …` (settings put the repo
root on the path), so never copy it.

## Where things live

| Path | What |
|---|---|
| `tracker/` | Models (`Student`, `TrackedRepo`, `ActivityInterval`, …) and the sync commands |
| `api/` | `/api/v1/` endpoints: `me/repos`, `ingest`, `public/summary` |
| `web/` | Sign-in, settings, members table, member pages, mentor area, privacy, delete my data |
| `config/` | Settings and root URLs: keep edits small |

Add routes in `api/urls.py` or `web/urls.py`, not `config/urls.py`. Every API endpoint needs a
token except `public/summary`, which is CORS-limited to `CLUB_SITE_ORIGIN`.

## Deploy

The live site runs on Vercel + Supabase + GitHub Actions: [DEPLOY.md](DEPLOY.md).
On any other host it's a plain gunicorn app (`collectstatic`, `migrate`, `gunicorn config.wsgi`)
with `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`
and `CLUB_SITE_ORIGIN` set. Without a secret key the server refuses to start, on purpose.
