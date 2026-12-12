"""Point the Scoop manifest at a release, using the hash from its SHA256SUMS.txt.

Used by the release workflow. Tags that are not plain ``vX.Y.Z`` versions, or that are
not newer than the manifest's current version, leave the manifest unchanged.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ASSET = "wdd-windows-amd64.exe"
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)", re.ASCII)


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = _VERSION.fullmatch(text)
    if match is None:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def find_hash(sums: str, asset: str = ASSET) -> str:
    # splitlines() also strips the CR of the CRLF lines PowerShell writes.
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == asset and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            return parts[0].lower()
    raise ValueError(f"{asset} is not listed in SHA256SUMS.txt")


def update_manifest(manifest: dict, version: str, sha256: str) -> dict:
    template = manifest["autoupdate"]["architecture"]["64bit"]["url"]
    manifest["version"] = version
    manifest["architecture"]["64bit"]["url"] = template.replace("$version", version)
    manifest["architecture"]["64bit"]["hash"] = sha256
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True, help="release tag, e.g. v0.4.7")
    parser.add_argument("--sums", required=True, type=Path, help="the release's SHA256SUMS.txt")
    parser.add_argument("--manifest", required=True, type=Path, help="bucket/win-dev-doctor.json")
    args = parser.parse_args(argv)

    version = args.tag[1:] if args.tag.startswith("v") else ""
    new = parse_version(version)
    if new is None:
        print(f"Skipping {args.tag}: not a plain vX.Y.Z release tag")
        return 0

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    current = parse_version(manifest["version"])
    if current is not None and new <= current:
        print(f"Skipping {args.tag}: manifest is already at {manifest['version']}")
        return 0

    try:
        sha256 = find_hash(args.sums.read_text(encoding="ascii"))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    update_manifest(manifest, version, sha256)
    with args.manifest.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, indent=4, ensure_ascii=False) + "\n")
    print(f"Updated {args.manifest} to {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
