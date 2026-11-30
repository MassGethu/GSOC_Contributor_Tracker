"""Vercel build step (runs after dependencies are installed).

The Vercel project's Root Directory is backend/, but the shared time logic lives
in ../core/ (master context rule 4). Copy it into backend/core/ so it is bundled
with the function. The copy is git-ignored: the only real source is ../core/.

Vercel runs `collectstatic` itself because STATIC_ROOT is set, so this script
doesn't need to.
"""
import shutil
import sys
from pathlib import Path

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
