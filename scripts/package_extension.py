"""Build the extension zip students install from (E4). Run from the repo root:

    python3 scripts/package_extension.py        # -> dist/gsoc-tracker-extension-<version>.zip

Only the files Chrome needs go in: no tests, no tooling. Students unzip it and use
chrome://extensions -> Load unpacked (docs/SETUP.md, step 5).
"""
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
SKIP_DIRS = {"test", "node_modules"}
SKIP_FILES = {"package.json", "make_icons.py", ".DS_Store"}


def main() -> Path:
    version = json.loads((EXT / "manifest.json").read_text())["version"]
    out = ROOT / "dist" / f"gsoc-tracker-extension-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    folder = f"gsoc-tracker-extension-{version}"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(EXT.rglob("*")):
            rel = path.relative_to(EXT)
            if path.is_dir() or rel.parts[0] in SKIP_DIRS or path.name in SKIP_FILES:
                continue
            zf.write(path, f"{folder}/{rel.as_posix()}")
    return out


if __name__ == "__main__":
    path = main()
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
    print(f"{path.relative_to(ROOT)}: {len(names)} files")
    for name in names:
        print("  ", name)
