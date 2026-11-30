# Backend (Django + DRF)

Implements `docs/API.md`. Read the master context first.

## Run it locally

```bash
python3 -m venv .venv && source .venv/bin/activate    # from the repo root
pip install -r backend/requirements.txt
cd backend
cp .env.example .env              # DEBUG on, dev secret key
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver        # http://127.0.0.1:8000/admin/  and  /healthz/
pytest                            # backend tests
```

Needs Python 3.12+ (Django 6.1). The shared time logic is imported as
`from core.intervals import sessionize, union, ...` — settings put the repo root on
the path, so don't copy it.

## Who owns which files

One app per area, so the two backend builders rarely edit the same file.

| App / file | What goes there | Issues |
|---|---|---|
| `tracker/models.py`, `tracker/admin.py` | `Student`, `TrackedRepo`, `ActivityInterval` (API.md §6) | B1 |
| `tracker/management/commands/` | `sync_hackatime` | B4 |
| `api/` (`views.py`, `serializers.py`, `urls.py`) | `/api/v1/me/repos/`, `/api/v1/ingest/` | B2 |
| `api/` | `/api/v1/public/summary/` | B6 |
| `web/` (views, templates, `urls.py`) | Sign-in, repo registration, token page | B3 |
| `web/` | Dashboard table + student page | B5 |
| `web/` | Privacy & consent page, delete my data | M2 |
| `config/` | Settings and root URLs — shared, keep edits small | everyone |

Routes are already wired: `/api/v1/` → `api/urls.py`, `/dashboard/` → `web/urls.py`.
Add your routes in those files, not in `config/urls.py`.

Already configured in `config/settings.py`, so you don't need to:
- DRF with `TokenAuthentication`; every endpoint requires a token unless it says
  `permission_classes = [AllowAny]` (only the public summary should).
- CORS only for `/api/v1/public/`, only for `CLUB_SITE_ORIGIN`.
- `TIME_ZONE = "Asia/Kolkata"`, `USE_TZ = True` (stored in UTC).
- Staging: `DATABASE_URL` (Postgres), WhiteNoise for static files, HTTPS settings
  when `DJANGO_DEBUG` is off.

Not set up yet (belongs to the issue): GitHub sign-in via `django-allauth` (B3),
encrypted Hackatime token field (B1/B4).

## Deploying to staging

**Staging runs on Vercel + Supabase — follow [DEPLOY.md](DEPLOY.md).**

Any other host (e.g. Railway) works the same way as a plain gunicorn app:

```bash
pip install -r backend/requirements.txt
cd backend
python manage.py collectstatic --noinput
python manage.py migrate
gunicorn config.wsgi
```

Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`,
`DATABASE_URL` and `CLUB_SITE_ORIGIN` on the host. Without `DJANGO_SECRET_KEY` the
server refuses to start — on purpose. `GET /healthz/` returns `{"status": "ok"}`.
