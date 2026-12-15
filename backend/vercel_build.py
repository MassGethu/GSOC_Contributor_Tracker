"""Vercel build step (runs after dependencies are installed).

The Vercel project's Root Directory is backend/, but the shared time logic lives
in ../core/ (master context rule 4). Copy it into backend/core/ so it is bundled
with the function. The copy is git-ignored: the only real source is ../core/.

Vercel runs `collectstatic` itself because STATIC_ROOT is set, so this script
doesn't need to.
"""
import os
import shutil
import sys
from pathlib import Path
from time import monotonic, sleep

BACKEND = Path(__file__).resolve().parent
SOURCE = BACKEND.parent / "core"
TARGET = BACKEND / "core"

if not (SOURCE / "intervals.py").exists():
    sys.exit(f"vercel_build: {SOURCE} not found. In the Vercel project settings, turn on "
             "'Include files outside the root directory in the Build Step'.")

if TARGET.exists():
    shutil.rmtree(TARGET)
shutil.copytree(SOURCE, TARGET, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
print(f"vercel_build: copied {SOURCE} -> {TARGET}")


def wait_for_migrations():
    """Hold the build until GitHub Actions has migrated the app's database."""
    if not os.environ.get("DATABASE_URL"):
        sys.exit("vercel_build: set DATABASE_URL to the app's Supabase database.")

    import django
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()

    deadline = monotonic() + 180
    print("vercel_build: waiting for Django migrations on the app database", flush=True)
    while True:
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if not pending:
            print("vercel_build: all Django migrations are applied", flush=True)
            return
        remaining = deadline - monotonic()
        if remaining <= 0:
            names = ", ".join(f"{migration.app_label}.{migration.name}" for migration, _ in pending)
            sys.exit(f"vercel_build: pending migrations ({names}). Check Migrate staging DB in "
                     "GitHub Actions and redeploy after it succeeds.")
        sleep(min(5, remaining))


wait_for_migrations()
