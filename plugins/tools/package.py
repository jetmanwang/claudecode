#!/usr/bin/env python3
"""Build one zip per plugin for upload to the Plugins marketplace.

Usage:
    python plugins/tools/package.py [--out DIR] [--skip-validate]

Runs validate.py first and stops on errors. Archives are reproducible: entries
are sorted, timestamps are fixed (SOURCE_DATE_EPOCH if set), and build or
editor leftovers are left out. The plugin's files sit at the archive root, so
`qwen extensions install <name>-<version>.zip` works on the archive directly.
Writes DIR/SHA256SUMS next to the archives. Default DIR: <repo>/dist.
"""

import argparse
import hashlib
import json
import os
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from validate import JUNK_NAMES, JUNK_SUFFIXES  # noqa: E402


def fixed_time():
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", "315532800"))  # 1980-01-01, the zip minimum
    return time.gmtime(max(epoch, 315532800))[:6]


def package_files(plugin_dir):
    for path in sorted(plugin_dir.rglob("*")):
        parts = path.relative_to(plugin_dir).parts
        if any(p in JUNK_NAMES for p in parts) or path.suffix in JUNK_SUFFIXES:
            continue
        if path.is_symlink():
            raise SystemExit(f"refusing to package symlink {path}")
        if path.is_file():
            yield path, "/".join(parts)


def build(plugin_dir, version, out_dir):
    target = out_dir / f"{plugin_dir.name}-{version}.zip"
    stamp = fixed_time()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path, arcname in package_files(plugin_dir):
            info = zipfile.ZipInfo(arcname, date_time=stamp)
            mode = 0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, path.read_bytes())
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "dist"))
    parser.add_argument("--skip-validate", action="store_true")
    args = parser.parse_args()

    if not args.skip_validate:
        result = subprocess.run([sys.executable, str(HERE / "validate.py"), str(ROOT)])
        if result.returncode:
            print("validation failed; nothing was packaged", file=sys.stderr)
            return 1

    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    sums = []
    for entry in market["plugins"]:
        plugin_dir = (ROOT / entry["source"]).resolve()
        manifest = json.loads((plugin_dir / "qwen-extension.json").read_text(encoding="utf-8"))
        target = build(plugin_dir, manifest["version"], out_dir)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        sums.append(f"{digest}  {target.name}")
        with zipfile.ZipFile(target) as zf:
            count = len(zf.namelist())
        print(f"{target}  {target.stat().st_size / 1024:.0f} KB, {count} files")
    (out_dir / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(f"{out_dir / 'SHA256SUMS'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
