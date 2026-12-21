"""Regenerate or check the repository-root SHA256SUMS manifest.

The manifest lists every tracked file except itself, in `git ls-files` order,
as ``<sha256>  <path>`` lines. tests/test_integrity.py enforces the same rule.

    python tools/update_sha256sums.py          # rewrite SHA256SUMS
    python tools/update_sha256sums.py --check  # exit 1 if it is stale
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "SHA256SUMS"


def _tracked_files() -> list[str]:
    completed = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        timeout=10,
    )
    paths = (raw.decode("utf-8") for raw in completed.stdout.split(b"\0") if raw)
    return [path for path in paths if path != MANIFEST]


def render_manifest() -> str:
    lines = []
    for relative in _tracked_files():
        digest = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        lines.append(f"{digest}  {relative}\n")
    return "".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report a stale manifest without rewriting it")
    args = parser.parse_args(argv)

    expected = render_manifest()
    path = ROOT / MANIFEST
    current = path.read_text("utf-8") if path.exists() else ""
    if args.check:
        if current != expected:
            print(f"{MANIFEST} is stale; run: python tools/update_sha256sums.py", file=sys.stderr)
            return 1
        return 0
    if current != expected:
        path.write_text(expected, "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
