"""Smoke tests for the project skeleton. Feature tests go next to these, one file
per issue (e.g. tests/test_ingest.py for B2)."""
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings

BACKEND = Path(__file__).resolve().parent.parent


def test_healthz(client, db):          # healthz runs SELECT 1 against the database
    response = client.get("/healthz/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_shared_core_is_importable():
    # Backend must use the one shared time logic (master context rule 4).
    from core.intervals import GAP, sessionize  # noqa: F401
    assert GAP.total_seconds() == 300


def test_api_requires_auth_by_default():
    perms = settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]
    assert perms == ["rest_framework.permissions.IsAuthenticated"]


def test_cors_only_covers_public_endpoints():
    assert settings.CORS_URLS_REGEX == r"^/api/v1/public/.*$"


def test_production_refuses_to_start_without_secret_key(tmp_path):
    # Without DEBUG, a missing DJANGO_SECRET_KEY must stop the server from starting
    # instead of silently using a known key. Runs in a fresh process so it can't
    # affect the settings the other tests use.
    env = {k: v for k, v in os.environ.items()
           if k not in ("DJANGO_SECRET_KEY", "DJANGO_DEBUG")}
    env["PYTHONPATH"] = str(BACKEND)
    probe = (  # stub out .env loading so a developer's local .env can't mask the check
        "import dotenv; dotenv.load_dotenv = lambda *a, **k: False\n"
        "import importlib\n"
        "try:\n"
        "    importlib.import_module('config.settings')\n"
        "except Exception as e:\n"
        "    print(type(e).__name__)\n"
    )
    result = subprocess.run([sys.executable, "-c", probe], env=env, cwd=tmp_path,
                            capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "ImproperlyConfigured"


def test_healthz_fails_when_core_is_missing(client, monkeypatch):
    # On Vercel, core/ is copied in at build time; a broken copy must show up here.
    monkeypatch.setitem(sys.modules, "core.intervals", None)  # makes the import fail
    response = client.get("/healthz/")
    assert response.status_code == 500


def test_healthz_fails_when_the_database_is_unreachable(client, monkeypatch):
    # Staging once ran with no DATABASE_URL: Django fell back to SQLite, every page
    # that reads the database returned 500, and healthz still said "ok".
    from django.db import OperationalError, connection

    def broken_cursor(*args, **kwargs):
        raise OperationalError("unable to open database file")

    monkeypatch.setattr(connection, "cursor", broken_cursor)
    response = client.get("/healthz/")
    assert response.status_code == 500
    # Says which part failed, nothing about how it's configured.
    assert response.json() == {"status": "error", "detail": "database unreachable"}


def test_postgres_gets_pooler_settings():
    # Supabase's transaction pooler (port 6543) breaks server-side cursors.
    env = dict(os.environ, DJANGO_DEBUG="1",
               DATABASE_URL="postgres://user:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require")
    env["PYTHONPATH"] = str(BACKEND)
    probe = ("from config import settings as s; d = s.DATABASES['default']; "
             "print(d['DISABLE_SERVER_SIDE_CURSORS'], d['CONN_HEALTH_CHECKS'], "
             "d['OPTIONS'].get('sslmode'))")
    result = subprocess.run([sys.executable, "-c", probe], env=env, cwd=BACKEND,
                            capture_output=True, text=True, check=True)
    assert result.stdout.split() == ["True", "True", "require"]
