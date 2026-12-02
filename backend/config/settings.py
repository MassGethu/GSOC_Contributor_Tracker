"""Django settings for the GSoC tracker backend.

Everything secret or host-specific comes from environment variables
(backend/.env locally — see .env.example). Shared config: if your issue needs a
new setting, add it in its own clearly commented block to keep merges painless.
"""
import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
REPO_ROOT = BASE_DIR.parent

# The shared time logic lives in the repo-root `core/` package (master context
# rule 4). Make it importable as `from core.intervals import ...`.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

load_dotenv(BASE_DIR / ".env")


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Set DJANGO_SECRET_KEY (or DJANGO_DEBUG=1 for local development). "
            "Copy backend/.env.example to backend/.env to get started.")
    SECRET_KEY = "dev-only-insecure-key"

# Encrypts Student.hackatime_access_token (django-fernet-encrypted-fields). The key is
# derived from SECRET_KEY + this salt, so Vercel and the hourly sync workflow must share
# BOTH values, and changing either makes stored tokens unreadable (students reconnect).
SALT_KEY = os.environ.get("DJANGO_FIELD_ENCRYPTION_SALT", "")
if not SALT_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_FIELD_ENCRYPTION_SALT (see backend/DEPLOY.md).")
    SALT_KEY = "dev-only-insecure-salt"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework.authtoken",   # ingest tokens (API.md §2)
    "corsheaders",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.github",   # B3: sign in with GitHub
    # Ours — one app per area so the two backend builders rarely touch the same files
    "tracker",   # models, admin, management commands   (B1, B4)
    "api",       # DRF endpoints under /api/v1/          (B2, B6)
    "web",       # HTML pages: onboarding, dashboard     (B3, B5, M2)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# SQLite locally; staging sets DATABASE_URL (Supabase Postgres). The app on Vercel uses
# the *transaction pooler* (port 6543); GitHub Actions uses the session pooler (port
# 5432). See backend/DEPLOY.md.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=int(os.environ.get("DATABASE_CONN_MAX_AGE", "60")),
        # Poolers and paused databases drop idle connections; check before reuse.
        conn_health_checks=True,
    ),
}
if DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql":
    # Transaction-mode pooling (Supabase port 6543) breaks server-side cursors.
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
# Stored in UTC; displayed in IST. Day boundaries come from core.intervals (IST).
USE_TZ = True
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# On Vercel, `collectstatic` runs at build time and the CDN serves STATIC_ROOT, so
# the function itself may not contain those files. No *Manifest* storage, then:
# it would need staticfiles.json at runtime. WhiteNoise covers gunicorn/local.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
            else "whitenoise.storage.CompressedStaticFilesStorage"),
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "web:sign-in"
LOGIN_REDIRECT_URL = "web:start"      # routes to the next onboarding step
LOGOUT_REDIRECT_URL = "web:privacy"

# --- Sign in with GitHub (django-allauth, B3) ------------------------------------------
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",            # admin login
    "allauth.account.auth_backends.AuthenticationBackend",  # GitHub
]
SOCIALACCOUNT_PROVIDERS = {
    "github": {
        # No scopes: GitHub then shares only the public profile (login, name, avatar).
        # We don't need email or any repo access.
        "SCOPE": [],
        "APPS": [{
            "client_id": os.environ.get("GITHUB_OAUTH_CLIENT_ID", ""),
            "secret": os.environ.get("GITHUB_OAUTH_CLIENT_SECRET", ""),
        }],
    },
}
ACCOUNT_ADAPTER = "web.adapters.NoPasswordSignupAdapter"    # GitHub is the only way in
SOCIALACCOUNT_ADAPTER = "web.adapters.GitHubStudentAdapter" # creates the Student
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = False    # login starts with a POST (CSRF-protected)
SOCIALACCOUNT_STORE_TOKENS = False    # we never call GitHub as the student
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_LOGIN_METHODS = {"username"}
ACCOUNT_SIGNUP_FIELDS = ["username*"]

# --- Hackatime (B4) ---------------------------------------------------------------
# OAuth app registered at hackatime.hackclub.com/oauth/applications with the "read"
# scope. Only the web app needs these; the hourly sync uses each student's stored
# access token. Empty client ID = the Connect button says it isn't set up yet.
HACKATIME_BASE_URL = os.environ.get("HACKATIME_BASE_URL", "https://hackatime.hackclub.com")
HACKATIME_OAUTH_CLIENT_ID = os.environ.get("HACKATIME_OAUTH_CLIENT_ID", "")
HACKATIME_OAUTH_CLIENT_SECRET = os.environ.get("HACKATIME_OAUTH_CLIENT_SECRET", "")

# --- PR documentation (D1) ---------------------------------------------------------
# PDFs go to a private Supabase Storage bucket when these are set (staging), else to
# MEDIA_ROOT on disk (local development only: Vercel's disk is read-only, so with
# DEBUG off and no Supabase, uploads say they aren't set up yet). The service role
# key stays on the server; browsers only ever get short-lived signed URLs.
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_DOCS_BUCKET = os.environ.get("SUPABASE_DOCS_BUCKET", "docs")
MEDIA_ROOT = BASE_DIR / "media"
DOCS_LOCAL_STORAGE = DEBUG           # tests switch it on with the `settings` fixture
DOCS_MAX_BYTES = 10 * 1024 * 1024

# --- Django REST Framework (API.md §2) ------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    # Secure by default: public endpoints (B6) opt out with AllowAny explicitly.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
}

# --- CORS (API.md §3, B6) --------------------------------------------------------
# Only the public summary is readable cross-origin, and only by the club site.
# The extension doesn't need CORS: its host_permissions cover our server.
CORS_URLS_REGEX = r"^/api/v1/public/.*$"
CORS_ALLOWED_ORIGINS = env_list("CLUB_SITE_ORIGIN")

# --- Production hardening (only when DEBUG is off) ---------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "1") == "1"
    SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]   # host health checks often use plain HTTP
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
